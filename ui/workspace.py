"""Custom design page: Verilog editor, function check, measurements and ranking against the built-ins."""
import altair as alt
import pandas as pd
import streamlit as st

from arithsim import custom, designs, info, service
from ui.common import (GOALS, GREY, TEAL, active_lib_text, cached_custom, go, kv_panel, ordinal, page_header, set_panel, tile)

SYNTAX = ('<div class="bf-panel"><h4>Netlist reference</h4><ul class="bf-list">'
          '<li>input, output, wire, with [H:L] buses</li>'
          '<li>assign with ~ &amp; | ^ ~^ ?: and 1\'b0 / 1\'b1</li>'
          '<li>gates: and, or, xor, nand, nor, xnor, not, buf</li>'
          '<li>blocks: fa, ha, mux2, comp42</li>'
          '<li>one bit per operand: write a[0]</li>'
          '<li>first two inputs are the operands; sum bits first, carry-out last</li></ul></div>')


def _load_example():
    ex = st.session_state.get("mine_ex")
    if ex in custom.EXAMPLES:
        st.session_state["mine_mode"], st.session_state["mine_text"] = custom.EXAMPLES[ex]


def render():
    page_header("Custom design", "Verify and measure your own gate-level Verilog netlist and rank it against the built-in architectures.")
    first = next(iter(custom.EXAMPLES))
    st.session_state.setdefault("mine_mode", custom.EXAMPLES[first][0])
    st.session_state.setdefault("mine_text", custom.EXAMPLES[first][1])
    st.session_state.setdefault("mine_goal", "balanced")
    st.session_state.setdefault("lib", {})

    set_panel(SYNTAX)
    st.markdown('<div class="step"><b>1</b> Verilog netlist</div>', unsafe_allow_html=True)
    st.caption("Have a circuit diagram as an image? Attach it to Claude and say: “Convert this to a BitForge Verilog netlist”, "
               "then paste the result below.")
    left, right = st.columns([3, 2])
    right.selectbox("Start from an example", [""] + list(custom.EXAMPLES), key="mine_ex", on_change=_load_example,
                    format_func=lambda x: x or "Choose an example…")
    upf = right.file_uploader("…or upload a .v file", type=["v", "txt"], key="mine_file")
    right.caption("Supported: input/output/wire, `assign` with ~ & | ^ ?:, gates (and, or, xor, nand, nor, xnor, not), "
                  "and blocks fa, ha, mux2, comp42. One bit per operand: write a[0].")
    text = left.text_area("Netlist", key="mine_text", height=420, label_visibility="collapsed")
    if upf:
        text = upf.getvalue().decode("utf-8", errors="ignore")

    st.markdown('<div class="step"><b>2</b> Function to verify</div>', unsafe_allow_html=True)
    mode = st.segmented_control("Function", list(custom.MODES), format_func=custom.MODES.get, key="mine_mode",
                                label_visibility="collapsed") or "none"
    expr = None
    if mode == "expr":
        expr = st.text_input("Formula that must hold for every input", key="mine_expr",
                             placeholder="sum + 2*carry + 2*cout == x1 + x2 + x3 + x4 + cin",
                             help="Use your port names. Allowed: numbers, + - * % & | ^ << >> ~ and one comparison.")
    st.caption({"add": "First two input ports are the operands (same width); an optional 1-bit third input is the carry-in. "
                       "List the sum bits first and the carry-out last in the outputs.",
                "sub": "Checks the low bits of  first operand - second operand.",
                "mul_u": "Checks  first operand x second operand  (unsigned).",
                "mul_s": "Checks the signed (two's-complement) product.",
                "expr": "Write any relationship between your input and output port names.",
                "none": "Skips the correctness check and only measures the circuit."}[mode])

    with st.expander("Options"):
        goal = st.segmented_control("Priority", list(GOALS), format_func=GOALS.get, key="mine_goal") or "balanced"
        optimize = st.checkbox("Simplify my design first (merge duplicate and constant logic)", value=False,
                               help="Built-in designs are always simplified. Tick this to compare on equal terms; "
                                    "leave it off to measure your circuit exactly as drawn.")
        compare = st.checkbox("Rank it against the built-in architectures", value=True)
        vectors = st.slider("Random vectors for power", 512, 16384, 2048, step=512)
        up = st.file_uploader("Real cell data: Liberty file (.lib)", type=["lib", "txt"], key="mine_lib")
        lib_text = up.getvalue().decode("utf-8", errors="ignore") if up else active_lib_text()

    try:
        r = cached_custom(text, mode, expr, optimize, vectors, goal, lib_text, compare)
    except custom.CustomError as e:
        st.error(f"**Problem with your design:** {e}"); return
    row, v = r["row"], r["verify"]

    ports = " · ".join(f"{k}[{n}]" for k, n in r["ports"]["inputs"].items()) + "  →  " + \
            " · ".join(f"{k}[{n}]" for k, n in r["ports"]["outputs"].items())

    if v["checked"] and v["ok"]:
        st.success(f"Verified: matches the expected function on all {v['tested']} tested input combinations.")
    elif v["checked"]:
        st.error(f"Not correct: fails on {v['bad']} of {v['tested']} tested inputs. First failure: {v['example']}. "
                 "Fix the circuit, then it will be ranked.")
    else:
        st.warning("Function not checked. Choose what it should compute in step 2 to verify it.")
    st.caption(f"Ports: {ports} · {row['gates']} gates used" +
               (f" · {r['unused_gates']} unused gates ignored" if r["unused_gates"] else ""))

    others = [x for x in r["ranked"] if x["arch"] != "your_design"]
    def sub(key, lower, higher):
        if not others: return ""
        med = float(pd.Series([x[key] for x in others]).median()); d = (row[key] / med - 1) * 100 if med else 0
        cls = "flat" if abs(d) < 1 else ("good" if d < 0 else "bad")
        txt = "about typical" if abs(d) < 1 else f"{abs(d):.0f}% {lower if d < 0 else higher} than typical built-in"
        return f'<span class="{cls}">{txt}</span>'
    tiles = "".join(tile(lbl, fmt(row[k]), sub(k, lo, hi)) for lbl, k, fmt, lo, hi in (
        ("Speed", "delay_ps", info.fmt_time, "faster", "slower"), ("Size", "area_um2", info.fmt_area, "smaller", "larger"),
        ("Power", "power_uW", info.fmt_power, "lower", "higher"), ("Energy", "pdp_fJ", info.fmt_energy, "lower", "higher")))
    mine = r["mine"]
    head = (f'Ranks <b>{ordinal(mine["rank"])} of {len(r["ranked"])}</b> against built-in {designs.KINDS[r["family"]]} at {r["n"]} bits'
            if mine else "Your design's measurements")
    st.markdown(f'<div class="winner"><div class="kicker">Custom design</div><div class="name" style="font-size:1.9rem">{head}</div>'
                f'<div class="stats">{tiles}{tile("Gates", row["gates"], f"depth {row["depth"]}")}</div></div>', unsafe_allow_html=True)

    if not compare or not r["family"]:
        st.info("Choose Adder, Subtractor or Multiplier in step 2 (and keep ranking on) to compare it with the built-in architectures.")
    if mine:
        keys = (("delay_ps", "speed"), ("area_um2", "size"), ("power_uW", "power"), ("pdp_fJ", "energy"))
        pos = []
        for k, nm in keys:
            order = sorted(r["ranked"], key=lambda x: x[k]); pos.append(f"{ordinal(order.index(next(x for x in order if x['arch'] == 'your_design')) + 1)} in {nm}")
        st.markdown(("".join(f'<span class="pill">{p}</span>' for p in pos)) +
                    ('<span class="pill good">top trade-off (Pareto-optimal)</span>' if mine["pareto"] else ""), unsafe_allow_html=True)
        st.markdown("##### How it compares")
        st.markdown("\n".join(f"- {s}" for s in service.explain_vs(mine, r["ranked"])))
        if not optimize:
            st.caption("Built-in designs are simplified automatically (shared and constant logic removed), while yours is measured as drawn. "
                       "Tick “Simplify my design first” under Options to compare on equal terms.")

        d = pd.DataFrame(r["ranked"]); d["name"] = d["arch"].map(info.pretty)
        d["role"] = ["Your design" if a == "your_design" else ("Built-in (top trade-off)" if p else "Built-in")
                     for a, p in zip(d["arch"], d["pareto"])]
        x = alt.X("area_um2:Q", title="Size: area (µm²)", scale=alt.Scale(zero=False))
        y = alt.Y("delay_ps:Q", title="Delay (ps)", scale=alt.Scale(zero=False))
        tip = [alt.Tooltip("name:N", title="Design"), alt.Tooltip("delay_ps:Q", title="Delay (ps)", format=".1f"),
               alt.Tooltip("area_um2:Q", title="Area (µm²)", format=".1f"), alt.Tooltip("power_uW:Q", title="Power (µW)", format=".2f")]
        st.markdown("##### Speed vs size")
        st.caption("Lower-left is better. Your design is the orange bubble.")
        bub = alt.Chart(d).mark_circle(opacity=0.92).encode(
            x=x, y=y, size=alt.Size("power_uW:Q", legend=None, scale=alt.Scale(range=[120, 900])),
            color=alt.Color("role:N", title=None, scale=alt.Scale(domain=["Your design", "Built-in (top trade-off)", "Built-in"],
                                                                  range=["#f97316", TEAL, GREY])), tooltip=tip)
        lab = alt.Chart(d).mark_text(align="left", dx=11, fontSize=11).encode(x=x, y=y, text="name:N")
        st.altair_chart((bub + lab).properties(height=400).interactive())
        with st.expander("See the full ranking"):
            C = st.column_config
            st.dataframe(d[["rank", "name", "score", "delay_ps", "area_um2", "power_uW", "pdp_fJ"]], hide_index=True, column_config={
                "rank": C.NumberColumn("#", width="small"), "name": C.TextColumn("Design"),
                "score": C.ProgressColumn("Score", min_value=0.0, max_value=1.0, format="%.2f"),
                "delay_ps": C.NumberColumn("Delay (ps)", format="%.1f"), "area_um2": C.NumberColumn("Area (µm²)", format="%.1f"),
                "power_uW": C.NumberColumn("Power (µW)", format="%.2f"), "pdp_fJ": C.NumberColumn("Energy (fJ)", format="%.2f")})
    st.markdown("**Critical path** (slowest route, input to output)")
    st.code(row["crit_path"].replace(">", " > "), language=None)
    set_panel(kv_panel("Verification", [("Function", custom.MODES.get(mode, mode)),
                                        ("Result", "not checked" if not v["checked"] else ("passed" if v["ok"] else "failed")),
                                        ("Vectors tested", v["tested"])])
              + kv_panel("Measurements", [("Delay", info.fmt_time(row["delay_ps"])), ("Area", info.fmt_area(row["area_um2"])),
                                          ("Power", info.fmt_power(row["power_uW"])), ("Energy", info.fmt_energy(row["pdp_fJ"])),
                                          ("Gates", row["gates"]), ("Logic depth", row["depth"])])
              + SYNTAX)

    # ---------- save to library ----------
    st.markdown('<div class="step"><b>3</b> Save to library</div>', unsafe_allow_html=True)
    lib = st.session_state.setdefault("lib", {})
    n1, n2, n3 = st.columns([3, 1, 1])
    name = n1.text_input("Design name", key="mine_name", placeholder="Design name, for example cla16_v1",
                         label_visibility="collapsed").strip()
    if n2.button("Save to library", type="primary", use_container_width=True, disabled=not name):
        lib[name] = dict(text=text, mode=mode, expr=expr, optimize=optimize, family=r["family"], n=r["n"])
        st.success(f"Saved \u201c{name}\u201d. Open the Library to compare it, or find it in the Architecture explorer ranking.")
    n3.button("Open library", use_container_width=True, on_click=go, args=("library",))
