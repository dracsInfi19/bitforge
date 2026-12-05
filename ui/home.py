"""Overview page: welcome, key figures, shortcuts, recent activity and a getting-started checklist."""
import time

import pandas as pd
import streamlit as st

import gate
import theme
from arithsim import designs
from ui.common import GOALS, KINDS, active_lib_text, default_panel, go, kv_panel, page_header, set_panel, settings


def _kpi(label, value, sub=""):
    return f'<div class="bf-kpi"><div class="l">{label}</div><div class="v">{value}</div><div class="d">{sub}</div></div>'


def _session_left(user):
    started = user.get("verified_at")
    if user.get("dev") or not started:
        return "Local mode", "gateway check disabled"
    left = max(0, int(gate.SESSION_SECONDS - (time.time() - started)))
    return f"{left // 3600} h {left % 3600 // 60} min", "until sign-in is required again"


def render():
    user = st.session_state.get(gate.USER_KEY) or {}
    prefs, lib = settings(), st.session_state.get("lib", {})
    acts = st.session_state.get("activity", [])
    page_header("Overview", "Workspace summary, shortcuts and recent activity.")

    left, right = st.columns([3, 2])
    with left:
        st.markdown('<div class="bf-hello"><div class="t">Arithmetic circuit analysis</div><div class="s">'
                    'Generate, verify, measure and rank adders, multipliers, subtractors and compressors, or analyse your own '
                    'Verilog netlist. Designs are compared on delay, area, power and energy using Pareto and TOPSIS selection.'
                    '</div></div>', unsafe_allow_html=True)
        st.button("Open Architecture explorer", type="primary", icon=":material/analytics:", use_container_width=True,
                  on_click=go, args=("explorer",))
        st.button("Analyse a custom netlist", icon=":material/memory:", use_container_width=True, on_click=go, args=("workspace",))
    with right:
        theme.scene(236)

    sess, sess_sub = _session_left(user)
    cells = st.session_state.get("lib_name")
    k = st.columns(4)
    k[0].markdown(_kpi("Saved designs", len(lib), "in the Library"), unsafe_allow_html=True)
    k[1].markdown(_kpi("Cell data", cells or "Illustrative", "Liberty file loaded" if cells else "load a Liberty file in Settings"), unsafe_allow_html=True)
    k[2].markdown(_kpi("Default circuit", KINDS[prefs["kind"]], f'{prefs["width"]}-bit, {GOALS[prefs["goal"]]}'), unsafe_allow_html=True)
    k[3].markdown(_kpi("Session", sess, sess_sub), unsafe_allow_html=True)

    st.markdown("##### Shortcuts")
    s = st.columns(4)
    for col, (label, icon, page) in zip(s, (("Architecture explorer", "analytics", "explorer"), ("Custom design", "memory", "workspace"),
                                            ("Library", "folder_open", "library"), ("Learn", "menu_book", "learn"))):
        col.button(label, icon=f":material/{icon}:", use_container_width=True, on_click=go, args=(page,), key=f"short_{page}")

    st.markdown("##### Recent activity")
    if acts:
        st.dataframe(pd.DataFrame(acts), hide_index=True)
    else:
        st.markdown('<div class="bf-empty">No activity in this session yet.<br>Run a comparison in the Architecture explorer to see it here.</div>',
                    unsafe_allow_html=True)

    st.markdown("##### Getting started")
    steps = [("Run a comparison in the Architecture explorer", any(a["Action"] == "Explorer comparison" for a in acts)),
             ("Save a verified custom design to the Library", bool(lib)),
             ("Load a Liberty file for real cell data", bool(active_lib_text())),
             ("Read the metrics and methodology in Learn", bool(st.session_state.get("seen_learn")))]
    st.markdown("".join(f'<div class="bf-check {"done" if ok else ""}"><i>{"&#10003;" if ok else ""}</i><span>{t}</span></div>' for t, ok in steps),
                unsafe_allow_html=True)

    total = sum(len(designs.archs(kind, approx=True)) for kind in designs.KINDS)
    set_panel(kv_panel("Engine", [("Circuit types", len(designs.KINDS)), ("Built-in architectures", total),
                                  ("Verification", "golden model"), ("Ranking", "Pareto + TOPSIS")]) + default_panel("home"))
