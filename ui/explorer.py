"""Architecture explorer page: ranked comparison of the built-in architectures."""
import altair as alt
import pandas as pd
import streamlit as st

from arithsim import custom, designs, info, service
from arithsim.rank import LABEL, rank
from ui.common import (ACCENT, GOALS, GOAL_TEXT, GREY, KEYS, KINDS, ORANGE, TEAL, active_lib_text, cached_custom, cached_run,
                       cached_scaling, kv_panel, legend_panel, log_activity, page_header, set_panel, settings)


def render():
    page_header("Architecture explorer", "Rank the built-in adders, multipliers, subtractors and compressors for a chosen priority and width.")
    prefs = settings()
    for key, value in (("kind", prefs["kind"]), ("goal", prefs["goal"]), ("width", prefs["width"])):
        st.session_state.setdefault(key, value)
    # ============================ 3 simple choices ============================
    st.markdown('<div class="step"><b>1</b> Circuit type</div>', unsafe_allow_html=True)
    kind = st.segmented_control("Circuit", list(KINDS), format_func=KINDS.get,
                                key="kind", label_visibility="collapsed") or "add"

    st.markdown('<div class="step"><b>2</b> Optimization priority</div>', unsafe_allow_html=True)
    goal = st.segmented_control("Priority", list(GOALS), format_func=GOALS.get,
                                key="goal", label_visibility="collapsed") or "balanced"

    if kind == "cmp":
        n = 0
    else:
        st.markdown('<div class="step"><b>3</b> Operand width</div>', unsafe_allow_html=True)
        n = st.segmented_control("Width", [8, 16, 32, 64], format_func=lambda w: f"{w}-bit",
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
        method = st.selectbox("Ranking method", ["topsis", "weighted"], index=["topsis", "weighted"].index(prefs["method"]))
        vectors = st.slider("Random vectors for power", 512, 16384, prefs["vectors"], step=512)
        up = st.file_uploader("Real cell data: Liberty file (.lib)", type=["lib", "txt"])
        lib_text = up.getvalue().decode("utf-8", errors="ignore") if up else active_lib_text()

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
    log_activity("Explorer comparison", info.pretty(best["arch"]), f"{title}, {goal_txt}")
    set_panel(kv_panel("Selection", [("Circuit", title), ("Priority", goal_txt), ("Ranking method", method),
                                     ("Designs ranked", len(ranked))])
              + kv_panel("Best pick", [("Design", info.pretty(best["arch"])), ("Delay", info.fmt_time(best["delay_ps"])),
                                       ("Area", info.fmt_area(best["area_um2"])), ("Power", info.fmt_power(best["power_uW"])),
                                       ("Energy", info.fmt_energy(best["pdp_fJ"]))])
              + legend_panel(),
              context=(f"Circuit: {title}. Priority: {goal_txt}. Ranking method: {method}. "
                       f"Cell data: {'real library ' + lib['name'] if lib['cells'] else 'illustrative'}.\nTop designs (best first):\n"
                       + "\n".join(f"{r['rank']}. {info.pretty(r['arch'])}: delay {info.fmt_time(r['delay_ps'])}, "
                                   f"area {info.fmt_area(r['area_um2'])}, power {info.fmt_power(r['power_uW'])}, "
                                   f"energy {info.fmt_energy(r['pdp_fJ'])}, score {r['score']:.2f}"
                                   f"{', Pareto-optimal' if r['pareto'] else ''}" for r in ranked[:6])))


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
