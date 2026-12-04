"""BitForge: arithmetic circuit architecture comparison (arithsim engine).
Run with:  python -m streamlit run app.py"""
import altair as alt
import pandas as pd
import streamlit as st

import gate
import theme
from arithsim import custom, designs, info, service
from arithsim.rank import LABEL, PRESETS, rank

st.set_page_config(page_title="BitForge", page_icon="🔷", layout="wide", initial_sidebar_state="collapsed")

theme.apply()
user = gate.require_login()   # BitForge gateway access check; stops the script when not signed in
theme.header(user, gate.render_user_bar)
theme.hero()

KINDS = {"add": "Adders", "mul_u": "Multipliers", "sub": "Subtractors",
         "mul_s": "Signed multipliers", "cmp": "Compressors"}
WORKSPACES = {"explorer": "Architecture explorer", "custom": "Custom design workspace"}
GOALS = {"balanced": "Balanced", "high_speed": "Fastest", "low_power": "Lowest power",
         "low_area": "Smallest", "min_pdp": "Most efficient"}
GOAL_TEXT = {"balanced": "balanced performance", "high_speed": "speed", "low_power": "low power",
             "low_area": "small size", "min_pdp": "energy efficiency"}
KEYS = ("delay_ps", "area_um2", "power_uW", "pdp_fJ")
ACCENT, TEAL, GREY, ORANGE = "#6366f1", "#14b8a6", "#94a3b8", "#f97316"

st.markdown("<style>.stTextArea textarea{font-family:'JetBrains Mono',ui-monospace,Menlo,Consolas,monospace;font-size:.86rem;line-height:1.5;}</style>",
            unsafe_allow_html=True)


@st.cache_data(show_spinner="Building, verifying and measuring every design...")
def cached_run(kind, n, archs, vectors, approx, preset, custom, method, lib_text):
    return service.run(kind, n, list(archs), vectors, approx, preset,
                       dict(custom) if custom else None, method, lib_text)


@st.cache_data(show_spinner="Sweeping bit widths...")
def cached_scaling(kind, archs, widths, vectors, lib_text):
    return service.scaling(kind, list(archs), list(widths), vectors, lib_text)


@st.cache_data(show_spinner="Checking, measuring and ranking your design...")
def cached_custom(text, mode, expr, optimize, vectors, goal, lib_text, compare):
    return service.run_custom(text, mode, expr, optimize, vectors, goal, lib_text, compare)


def _load_example():
    ex = st.session_state.get("mine_ex")
    if ex in custom.EXAMPLES:
        st.session_state["mine_mode"], st.session_state["mine_text"] = custom.EXAMPLES[ex]


def _tile(label, value, sub=""):
    return (f'<div class="stat"><div class="l">{label}</div><div class="v">{value}</div>'
            f'<div class="d flat">{sub}</div></div>')


def ordinal(k):
    return f"{k}{'th' if 10 <= k % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(k % 10, 'th')}"


def render_custom():
    first = next(iter(custom.EXAMPLES))
    st.session_state.setdefault("mine_mode", custom.EXAMPLES[first][0])
    st.session_state.setdefault("mine_text", custom.EXAMPLES[first][1])
    st.session_state.setdefault("mine_goal", "balanced")
    st.session_state.setdefault("lib", {})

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
        lib_text = up.getvalue().decode("utf-8", errors="ignore") if up else None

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
    tiles = "".join(_tile(lbl, fmt(row[k]), sub(k, lo, hi)) for lbl, k, fmt, lo, hi in (
        ("Speed", "delay_ps", info.fmt_time, "faster", "slower"), ("Size", "area_um2", info.fmt_area, "smaller", "larger"),
        ("Power", "power_uW", info.fmt_power, "lower", "higher"), ("Energy", "pdp_fJ", info.fmt_energy, "lower", "higher")))
    mine = r["mine"]
    head = (f'Ranks <b>{ordinal(mine["rank"])} of {len(r["ranked"])}</b> against built-in {designs.KINDS[r["family"]]} at {r["n"]} bits'
            if mine else "Your design's measurements")
    st.markdown(f'<div class="winner"><div class="kicker">Custom design</div><div class="name" style="font-size:1.9rem">{head}</div>'
                f'<div class="stats">{tiles}{_tile("Gates", row["gates"], f"depth {row["depth"]}")}</div></div>', unsafe_allow_html=True)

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

    # ---------- library and comparison ----------
    st.markdown('<div class="step"><b>3</b> Library and comparison</div>', unsafe_allow_html=True)
    lib = st.session_state["lib"]
    n1, n2 = st.columns([3, 1])
    name = n1.text_input("Design name", key="mine_name", placeholder="Design name, for example cla16_v1",
                         label_visibility="collapsed").strip()
    if n2.button("Save to library", type="primary", use_container_width=True, disabled=not name):
        lib[name] = dict(text=text, mode=mode, expr=expr, optimize=optimize, family=r["family"], n=r["n"])
        st.success(f"Saved \u201c{name}\u201d.")
    st.caption("Saved designs with the same function and width are added to the ranking in the Architecture explorer "
               "(Customize, Include my saved designs).")
    if not lib:
        st.info("No saved designs yet. Verify a design above, give it a name and save it.")
        return

    st.dataframe(pd.DataFrame([{"Name": k, "Function": custom.MODES.get(v["mode"], v["mode"]),
                                "Width (bits)": v["n"], "In explorer": "Yes" if v["family"] else "No (no function selected)"}
                               for k, v in lib.items()]), hide_index=True)
    rm = st.multiselect("Remove from library", list(lib), key="lib_rm")
    if st.button("Remove selected", disabled=not rm):
        for k in rm:
            lib.pop(k, None)
        st.rerun()

    st.markdown("##### Compare designs")
    names = st.multiselect("Saved designs to compare", list(lib), default=list(lib)[:2], key="cmp_sel")
    chosen = [lib[k] for k in names]
    pairs = {(d["family"], d["n"]) for d in chosen}
    if not names:
        st.info("Select at least one saved design."); return
    if len(pairs) != 1 or None in {f for f, _ in pairs}:
        st.warning("Select designs with the same function (adder, subtractor or multiplier) and the same width."); return
    fam, nbits = next(iter(pairs))
    builtin = st.multiselect("Add built-in architectures", designs.archs(fam), format_func=info.pretty, key=f"cmp_b-{fam}-{nbits}")
    rows = []
    for k in names:
        d = lib[k]
        try:
            rr = cached_custom(d["text"], d["mode"], d["expr"], d["optimize"], vectors, goal, lib_text, False)
        except custom.CustomError as e:
            st.warning(f"{k}: {e}"); continue
        if rr["verify"]["ok"]:
            rows.append({**rr["row"], "arch": "custom:" + k, "kind": fam})
        else:
            st.warning(f"{k} fails its function check and was left out.")
    if builtin:
        rows += [x for x in cached_run(fam, nbits, tuple(builtin), vectors, False, "balanced", None, "topsis", lib_text)["rows"] if x["ok"]]
    if len(rows) < 2:
        st.info("Add another saved design or a built-in architecture to compare."); return

    cmpdf = pd.DataFrame(rows); cmpdf["Design"] = cmpdf["arch"].map(info.pretty)
    base = st.selectbox("Baseline", list(cmpdf["Design"]), key="cmp_base")
    b = cmpdf[cmpdf["Design"] == base].iloc[0]
    cols = [("delay_ps", "Delay (ps)"), ("area_um2", "Area (\u00b5m\u00b2)"), ("power_uW", "Power (\u00b5W)"),
            ("pdp_fJ", "Energy (fJ)"), ("gates", "Gates"), ("depth", "Logic depth")]
    out = cmpdf[["Design"]].copy()
    for m, lab in cols:
        out[lab] = cmpdf[m]; out[lab + " vs baseline"] = [(v / b[m] - 1) * 100 if b[m] else 0.0 for v in cmpdf[m]]
    C = st.column_config
    st.dataframe(out, hide_index=True, column_config={
        **{lab: C.NumberColumn(lab, format="%.2f") for _, lab in cols},
        **{lab + " vs baseline": C.NumberColumn(lab + " vs base", format="%+.1f%%") for _, lab in cols}})
    long = pd.DataFrame([{"Design": dn, "Metric": lab, "Change vs baseline (%)": (v / b[m] - 1) * 100 if b[m] else 0.0}
                         for m, lab in cols[:4] for dn, v in zip(cmpdf["Design"], cmpdf[m])])
    st.altair_chart(alt.Chart(long).mark_bar().encode(
        x=alt.X("Metric:N", sort=None, title=None), xOffset="Design:N",
        y=alt.Y("Change vs baseline (%):Q", title="Change vs baseline (%): negative is better"),
        color=alt.Color("Design:N", title=None),
        tooltip=["Design:N", "Metric:N", alt.Tooltip("Change vs baseline (%):Q", format="+.1f")]).properties(height=320))
    ax = alt.X("area_um2:Q", title="Size: area (\u00b5m\u00b2)", scale=alt.Scale(zero=False))
    ay = alt.Y("delay_ps:Q", title="Delay (ps)", scale=alt.Scale(zero=False))
    st.altair_chart((alt.Chart(cmpdf).mark_circle(opacity=0.92).encode(
        x=ax, y=ay, size=alt.Size("power_uW:Q", legend=None, scale=alt.Scale(range=[120, 900])), color=alt.Color("Design:N", title=None),
        tooltip=["Design:N", alt.Tooltip("delay_ps:Q", format=".1f"), alt.Tooltip("area_um2:Q", format=".1f")])
        + alt.Chart(cmpdf).mark_text(align="left", dx=11, fontSize=11).encode(x=ax, y=ay, text="Design:N")).properties(height=360).interactive())
    st.markdown("**Critical path of each design**")
    for _, rw in cmpdf.iterrows():
        st.caption(rw["Design"])
        st.code(rw["crit_path"].replace(">", " > "), language=None)


def render_explorer():
    # ============================ 3 simple choices ============================
    st.markdown('<div class="step"><b>1</b> Circuit type</div>', unsafe_allow_html=True)
    kind = st.segmented_control("Circuit", list(KINDS), default="add", format_func=KINDS.get,
                                key="kind", label_visibility="collapsed") or "add"

    st.markdown('<div class="step"><b>2</b> Optimization priority</div>', unsafe_allow_html=True)
    goal = st.segmented_control("Priority", list(GOALS), default="balanced", format_func=GOALS.get,
                                key="goal", label_visibility="collapsed") or "balanced"

    if kind == "cmp":
        n = 0
    else:
        st.markdown('<div class="step"><b>3</b> Operand width</div>', unsafe_allow_html=True)
        n = st.segmented_control("Width", [8, 16, 32, 64], default=16, format_func=lambda w: f"{w}-bit",
                                 key="width", label_visibility="collapsed") or 16

    # ============================ optional settings ============================
    with st.expander("Customize"):
        approx = st.checkbox("Include approximate designs", value=False, disabled=kind not in ("mul_u", "cmp"))
        all_archs = designs.archs(kind, approx)
        archs = st.multiselect("Architectures", all_archs, default=all_archs, key=f"archs-{kind}-{approx}",
                               format_func=info.pretty)
        own = st.checkbox("Use my own weights instead of the priority above", value=False)
        own_w = None
        if own:
            cs = st.columns(4)
            own_w = {m: c.slider(nm, 0, 10, d) for c, m, nm, d in zip(
                cs, KEYS, ("Speed", "Size", "Power", "Energy"), (3, 2, 2, 1))}
            if sum(own_w.values()) == 0:
                st.warning("All weights are zero, using the priority above."); own_w = None
        saved = {k: v for k, v in st.session_state.get("lib", {}).items() if v.get("family") == kind and v.get("n") == n}
        if saved:
            picked = st.multiselect("Include my saved designs (same circuit type and width)", list(saved), default=list(saved),
                                    key=f"inc-{kind}-{n}")
        else:
            picked = []
            st.caption("No saved designs match this circuit type and width. Save one in the Custom design workspace to rank it here.")
        method = st.selectbox("Ranking method", ["topsis", "weighted"])
        vectors = st.slider("Random vectors for power", 512, 16384, 2048, step=512)
        up = st.file_uploader("Real cell data: Liberty file (.lib)", type=["lib", "txt"])
        lib_text = up.getvalue().decode("utf-8", errors="ignore") if up else None

    if not archs:
        st.info("Select at least one architecture under Customize."); return

    # ============================ live result ============================
    try:
        res = cached_run(kind, n, tuple(archs), vectors, approx, goal,
                         tuple(sorted(own_w.items())) if own_w else None, method, lib_text)
    except Exception as e:
        st.error(f"Could not run: {e}"); return

    ranked, lib = res["ranked"], res["lib"]
    for r in res["failed"]:
        st.error(f"{info.pretty(r['arch'])} failed verification" + (f": {r['error']}" if "error" in r else "") + " and was excluded.")
    extra = []
    for nm in picked:
        d = saved[nm]
        try:
            rr = cached_custom(d["text"], d["mode"], d["expr"], d["optimize"], vectors, goal, lib_text, False)
        except custom.CustomError as ex:
            st.warning(f"Saved design \u201c{nm}\u201d could not be analysed: {ex}"); continue
        if rr["verify"]["ok"]:
            extra.append({**rr["row"], "arch": "custom:" + nm, "kind": kind})
        else:
            st.warning(f"Saved design \u201c{nm}\u201d fails its function check and was excluded.")
    if extra:
        ranked = rank(res["rows"] + extra, res["weights"], res["method"], res["lead"])
    if not ranked:
        st.error("No design passed functional verification."); return

    df = pd.DataFrame(ranked)
    df["name"] = df["arch"].map(info.pretty)
    df["role"] = ["Best pick" if i == 0 else ("Your design" if a.startswith("custom:") else ("Also strong" if p else "Others"))
                  for i, (a, p) in enumerate(zip(df["arch"], df["pareto"]))]
    best = ranked[0]
    title = f"{n}-bit {designs.KINDS[kind]}" if n else designs.KINDS[kind]
    goal_txt = "your custom weights" if own_w else GOAL_TEXT[goal]


    def stat(label, key, fmt, lower, higher):
        med = float(df[key].median()); d = (best[key] / med - 1) * 100 if med else 0
        cls, txt = ("flat", "about typical") if abs(d) < 1 else (("good" if d < 0 else "bad"),
                    f"{abs(d):.0f}% {lower if d < 0 else higher} than typical")
        return f'<div class="stat"><div class="l">{label}</div><div class="v">{fmt(best[key])}</div><div class="d {cls}">{txt}</div></div>'


    st.markdown(
        f'<div class="winner"><div class="kicker">Recommended: {title} for {goal_txt}</div>'
        f'<div class="name">{info.pretty(best["arch"])}</div>'
        f'<div class="desc">{info.describe(kind, best["arch"])}</div>'
        f'<div class="stats">{stat("Speed", "delay_ps", info.fmt_time, "faster", "slower")}'
        f'{stat("Size", "area_um2", info.fmt_area, "smaller", "larger")}'
        f'{stat("Power", "power_uW", info.fmt_power, "lower", "higher")}'
        f'{stat("Energy", "pdp_fJ", info.fmt_energy, "lower", "higher")}</div></div>', unsafe_allow_html=True)

    if best.get("nmed", 0) > 0 or best.get("er", 0) > 0:
        st.warning(f"This pick is an **approximate** design (wrong on about {best['er']:.0%} of inputs). "
                   "Untick “Include approximate designs” under Customize if you need exact results.")

    if lib["cells"]:
        st.markdown(f'<span class="pill good">Real cell data: {lib["name"]}</span>'
                    f'<span class="muted">{len(ranked)} designs verified and compared</span>', unsafe_allow_html=True)
    else:
        st.markdown('<span class="pill warn">Illustrative cell data: rankings are meaningful, exact values are not</span>'
                    f'<span class="muted">{len(ranked)} designs verified and compared</span>', unsafe_allow_html=True)
    if lib["missing"]:
        st.warning("Not in the library (placeholder used): " + ", ".join(lib["missing"]))

    st.markdown("##### Why this one")
    st.markdown("\n".join(f"- {line}" for line in service.explain(ranked)))

    if len(ranked) > 1:
        st.markdown("##### Runner-ups")
        cs = st.columns(min(2, len(ranked) - 1))
        for c, r, medal in zip(cs, ranked[1:3], ("2nd place", "3rd place")):
            c.markdown(f'<div class="card"><div class="r">{medal}</div><div class="t">{info.pretty(r["arch"])}</div>'
                       f'<div class="m">{info.fmt_time(r["delay_ps"])} · {info.fmt_area(r["area_um2"])} · '
                       f'{info.fmt_power(r["power_uW"])}</div></div>', unsafe_allow_html=True)

    # ---- one clean chart ----
    st.markdown("##### Speed vs size")
    st.caption("Lower-left is better: faster and smaller. Bigger bubbles use more power. Hover for details.")
    tip = [alt.Tooltip("name:N", title="Design"), alt.Tooltip("delay_ps:Q", title="Delay (ps)", format=".1f"),
           alt.Tooltip("area_um2:Q", title="Area (µm²)", format=".1f"), alt.Tooltip("power_uW:Q", title="Power (µW)", format=".2f"),
           alt.Tooltip("pdp_fJ:Q", title="Energy (fJ)", format=".2f")]
    x = alt.X("area_um2:Q", title="Size: area (µm²)", scale=alt.Scale(zero=False))
    y = alt.Y("delay_ps:Q", title="Delay (ps)", scale=alt.Scale(zero=False))
    bub = alt.Chart(df).mark_circle(opacity=0.92).encode(
        x=x, y=y, size=alt.Size("power_uW:Q", legend=None, scale=alt.Scale(range=[120, 900])),
        color=alt.Color("role:N", title=None, scale=alt.Scale(domain=["Best pick", "Your design", "Also strong", "Others"],
                                                              range=[ACCENT, ORANGE, TEAL, GREY])), tooltip=tip)
    lab = alt.Chart(df).mark_text(align="left", dx=11, fontSize=11).encode(x=x, y=y, text="name:N")
    st.altair_chart((bub + lab).properties(height=400).interactive())

    # ---- all designs, simple table ----
    with st.expander(f"See all {len(ranked)} designs"):
        t = df.assign(Pareto=df["pareto"].map({True: "★", False: ""}))[
            ["rank", "name", "score", "delay_ps", "area_um2", "power_uW", "pdp_fJ", "Pareto"]]
        C = st.column_config
        st.dataframe(t, hide_index=True, column_config={
            "rank": C.NumberColumn("#", width="small"), "name": C.TextColumn("Design"),
            "score": C.ProgressColumn("Score", min_value=0.0, max_value=1.0, format="%.2f"),
            "delay_ps": C.NumberColumn("Delay (ps)", format="%.1f"), "area_um2": C.NumberColumn("Area (µm²)", format="%.1f"),
            "power_uW": C.NumberColumn("Power (µW)", format="%.2f"), "pdp_fJ": C.NumberColumn("Energy (fJ)", format="%.2f"),
            "Pareto": C.TextColumn("Top trade-off", help="★ = not beaten on speed, size and power at once")})
        st.download_button("Download results (CSV)", df.drop(columns=["crit_path", "role", "name"]).to_csv(index=False),
                           file_name=f"{kind}_{n}_comparison.csv")

    # ============================ deeper analysis (hidden by default) ============================
    with st.expander("Full analysis: charts, compare two, width sweep, details, guide"):
        t_chart, t_cmp, t_scale, t_det, t_guide = st.tabs(
            ["Charts", "Compare two", "Scaling vs width", "Details", "Guide"])

        with t_chart:
            st.markdown("**Metric by metric** (blue = top trade-off, grey = beaten; shorter bar is better)")
            for pair in (KEYS[:2], KEYS[2:]):
                for c, m in zip(st.columns(2), pair):
                    c.altair_chart(alt.Chart(df).mark_bar().encode(
                        x=alt.X(f"{m}:Q", title=LABEL[m]), y=alt.Y("name:N", sort="x", title=None),
                        color=alt.condition(alt.datum.pareto == True, alt.value(ACCENT), alt.value(GREY)),  # noqa: E712
                        tooltip=tip).properties(height=max(160, 26 * len(df))))
            st.markdown("**Heatmap** (each column scaled from best = green to worst = red)")
            long = []
            for m in KEYS:
                lo, hi = df[m].min(), df[m].max()
                for _, r in df.iterrows():
                    long.append(dict(name=r["name"], metric=LABEL[m], value=r[m], norm=0.0 if hi == lo else (r[m] - lo) / (hi - lo)))
            L = pd.DataFrame(long)
            base = alt.Chart(L).encode(x=alt.X("metric:N", title=None, sort=[LABEL[m] for m in KEYS]),
                                       y=alt.Y("name:N", title=None, sort=list(df["name"])))
            heat = base.mark_rect().encode(color=alt.Color("norm:Q", title="worse →", scale=alt.Scale(
                scheme="redyellowgreen", reverse=True, domain=[0, 1])), tooltip=["name:N", "metric:N", alt.Tooltip("value:Q", format=".2f")])
            txt = base.mark_text(fontSize=11).encode(text=alt.Text("value:Q", format=".1f"), color=alt.value("black"))
            st.altair_chart((heat + txt).properties(height=max(200, 30 * len(df))))

        with t_cmp:
            names = list(df["name"])
            if len(names) < 2:
                st.info("Need at least two verified designs to compare.")
            else:
                ca, cb = st.columns(2)
                A = ca.selectbox("Design A", names, index=0); B = cb.selectbox("Design B", names, index=1)
                ra = next(r for r in ranked if info.pretty(r["arch"]) == A)
                rb = next(r for r in ranked if info.pretty(r["arch"]) == B)
                keys = list(KEYS) + ["adp", "edp", "padp", "gates", "transistors", "depth"]
                rows = [{"Metric": LABEL.get(k, k.capitalize()), "A": ra[k], "B": rb[k],
                         "B vs A (%)": (rb[k] / ra[k] - 1) * 100 if ra[k] else 0.0} for k in keys]
                cdf = pd.DataFrame(rows)
                st.dataframe(cdf, hide_index=True, column_config={
                    "A": st.column_config.NumberColumn(A, format="%.2f"), "B": st.column_config.NumberColumn(B, format="%.2f"),
                    "B vs A (%)": st.column_config.NumberColumn(format="%+.1f%%")})
                d = cdf[cdf["Metric"].isin([LABEL[k] for k in KEYS])].rename(columns={"B vs A (%)": "diff"})
                st.altair_chart(alt.Chart(d).mark_bar().encode(
                    x=alt.X("Metric:N", sort=None, title=None), y=alt.Y("diff:Q", title="B vs A (%): negative = B is better"),
                    color=alt.condition(alt.datum.diff < 0, alt.value("#16a34a"), alt.value("#dc2626")),
                    tooltip=["Metric:N", alt.Tooltip("diff:Q", format="+.1f")]).properties(height=280))

        with t_scale:
            if kind == "cmp":
                st.info("Compressors have no bit width.")
            else:
                st.write("See how the ranking changes as circuits get wider.")
                widths = st.multiselect("Widths", [4, 8, 12, 16, 24, 32, 48, 64], default=[8, 16, 32, 64])
                ckey = (kind, tuple(archs), lib_text)
                if st.button("Run width sweep") and widths:
                    with st.spinner("Sweeping..."):
                        st.session_state["scale"] = (ckey, cached_scaling(kind, tuple(archs), tuple(sorted(widths)), 2048, lib_text))
                scaled = st.session_state.get("scale")
                if scaled and scaled[0] == ckey and scaled[1]:
                    sdf = pd.DataFrame(scaled[1]); sdf["name"] = sdf["arch"].map(info.pretty)
                    logy = st.checkbox("Log scale", value=False)
                    for pair in (("delay_ps", "area_um2"), ("power_uW", "pdp_fJ")):
                        for c, m in zip(st.columns(2), pair):
                            c.altair_chart(alt.Chart(sdf).mark_line(point=True).encode(
                                x=alt.X("n:O", title="Bit width"),
                                y=alt.Y(f"{m}:Q", title=LABEL[m], scale=alt.Scale(type="log" if logy else "linear", zero=not logy)),
                                color=alt.Color("name:N", title="Design"),
                                tooltip=["name:N", "n:O", alt.Tooltip(f"{m}:Q", format=".2f")]).properties(height=300))
                    st.markdown("**Lowest energy (PDP) at each width**")
                    idx = sdf.groupby("n")["pdp_fJ"].idxmin()
                    st.dataframe(sdf.loc[idx, ["n", "name", "delay_ps", "area_um2", "power_uW", "pdp_fJ"]].round(3), hide_index=True)

        with t_det:
            pick = st.selectbox("Design", list(df["name"]), key="detail_pick")
            r = next(x for x in ranked if info.pretty(x["arch"]) == pick)
            st.caption(info.describe(kind, r["arch"]))
            c = st.columns(5)
            c[0].metric("Delay", info.fmt_time(r["delay_ps"])); c[1].metric("Area", info.fmt_area(r["area_um2"]))
            c[2].metric("Power", info.fmt_power(r["power_uW"])); c[3].metric("Energy", info.fmt_energy(r["pdp_fJ"]))
            c[4].metric("Rank", f"#{r['rank']}")
            left, right = st.columns(2)
            with left:
                st.write(f"{r['gates']} gates · {r['transistors']} transistors · logic depth {r['depth']}")
                st.write(f"Dynamic power {r['dyn_uW']:.2f} µW, leakage {r['leak_uW']:.3f} µW")
                if r["nmed"] > 0 or r["er"] > 0:
                    st.write(f"Approximate design: error rate {r['er']:.1%}, NMED {r['nmed']:.4f}, MRED {r['mred']:.4f}")
                else:
                    st.write("Output matches the golden model on every tested input.")
            is_custom = r["arch"].startswith("custom:")
            with right:
                if is_custom:
                    st.caption("Saved custom design: measured from the netlist stored in the library.")
                else:
                    mix = service.gate_mix(kind, r["arch"], n)
                    st.altair_chart(alt.Chart(pd.DataFrame({"gate": list(mix), "count": list(mix.values())})).mark_bar().encode(
                        x=alt.X("count:Q"), y=alt.Y("gate:N", sort="-x", title=None), color=alt.value(ACCENT),
                        tooltip=["gate:N", "count:Q"]).properties(height=200, title="Gate mix"))
            st.markdown("**Critical path** (input to output)")
            st.code(r["crit_path"].replace(">", " > "), language=None)
            if is_custom:
                nm = r["arch"][len("custom:"):]
                st.download_button("Download this netlist", saved[nm]["text"], file_name=f"{nm}.v")
            else:
                mod = f"{kind}_{r['arch'].replace('+', '_')}_{n}"
                st.download_button("Download this design as Verilog", custom.export_verilog(designs.build(kind, r["arch"], n), mod),
                                   file_name=f"{mod}.v")

        with t_guide:
            st.markdown("**What the numbers mean**")
            st.table(pd.DataFrame({"Term": list(info.METRICS), "Meaning": list(info.METRICS.values())}))
            st.markdown(f"**Architectures in this comparison ({designs.KINDS[kind]})**")
            st.table(pd.DataFrame([{"Design": info.pretty(a), "What it is": info.describe(kind, a)} for a in archs]))
            st.markdown("**Keep in mind**  \n- Without a Liberty file the cell numbers are illustrative: rankings and trends are meaningful, "
                        "absolute ps/µW are not.  \n- Power uses random-input switching and ignores glitches.  \n"
                        "- Carry-skip looks slower than it is because static timing counts a path that never switches.")


# ============================ workspace switch ============================
workspace = st.segmented_control("Workspace", list(WORKSPACES), default="explorer", format_func=WORKSPACES.get,
                                 key="workspace", label_visibility="collapsed") or "explorer"
(render_explorer if workspace == "explorer" else render_custom)()

theme.footer()
