"""Library page: saved custom designs, removal, and side-by-side comparison."""
import altair as alt
import pandas as pd
import streamlit as st

from arithsim import custom, designs, info
from ui.common import active_lib_text, cached_custom, cached_run, go, kv_panel, note_panel, page_header, set_panel, settings


def render():
    page_header("Library", "Saved custom designs. Compare them with each other and with the built-in architectures.")
    lib = st.session_state.setdefault("lib", {})
    vectors, goal, lib_text = settings()["vectors"], "balanced", active_lib_text()
    set_panel(kv_panel("Library", [("Saved designs", len(lib)), ("Usable in explorer", sum(1 for v in lib.values() if v["family"]))])
              + note_panel("Notes", ["Designs with the same function and width are ranked together in the Architecture explorer.",
                                     "The library is kept for the current browser session."]))
    if not lib:
        st.markdown('<div class="bf-empty">No saved designs yet.<br>Verify a netlist in Custom design, name it and save it here.</div>',
                    unsafe_allow_html=True)
        st.button("Open Custom design", type="primary", on_click=go, args=("workspace",))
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
