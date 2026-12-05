"""Settings page: explorer defaults, power-analysis options and the global Liberty cell library."""
import streamlit as st

from arithsim import liberty
from ui.common import DEFAULTS, GOALS, KINDS, default_panel, kv_panel, page_header, set_panel, settings


def render():
    s = settings()
    page_header("Settings", "Defaults for the Architecture explorer, analysis options and cell data. Kept for the current session.")

    st.markdown('<div class="step"><b>1</b> Explorer defaults</div>', unsafe_allow_html=True)
    s["kind"] = st.segmented_control("Default circuit", list(KINDS), default=s["kind"], format_func=KINDS.get, key="set_kind") or s["kind"]
    s["goal"] = st.segmented_control("Default priority", list(GOALS), default=s["goal"], format_func=GOALS.get, key="set_goal") or s["goal"]
    s["width"] = st.segmented_control("Default width", [8, 16, 32, 64], default=s["width"], format_func=lambda w: f"{w}-bit", key="set_width") or s["width"]
    if st.button("Apply to the Architecture explorer now"):
        st.session_state["kind"], st.session_state["goal"], st.session_state["width"] = s["kind"], s["goal"], s["width"]
        st.success("Explorer selection updated.")

    st.markdown('<div class="step"><b>2</b> Analysis options</div>', unsafe_allow_html=True)
    s["vectors"] = st.slider("Random vectors for power estimation", 512, 16384, s["vectors"], step=512, key="set_vectors",
                             help="More vectors give a steadier power estimate and take longer.")
    s["method"] = st.selectbox("Ranking method", ["topsis", "weighted"], index=["topsis", "weighted"].index(s["method"]), key="set_method")

    st.markdown('<div class="step"><b>3</b> Cell data (Liberty)</div>', unsafe_allow_html=True)
    st.caption("A Liberty (.lib) file replaces the illustrative cell numbers on every page.")
    up = st.file_uploader("Liberty file", type=["lib", "txt"], key="set_lib", label_visibility="collapsed")
    if up is not None:
        text = up.getvalue().decode("utf-8", errors="ignore")
        try:
            found = liberty.load_text(text, apply=False)
            st.session_state["lib_text"], st.session_state["lib_name"] = text, found["name"]
        except Exception as e:
            st.error(f"Could not read this Liberty file: {e}")
    if st.session_state.get("lib_text"):
        st.success(f"Active library: {st.session_state.get('lib_name')}")
        st.button("Remove library", on_click=lambda: [st.session_state.pop(k, None) for k in ("lib_text", "lib_name")])
    else:
        st.info("No library loaded: illustrative cell data is in use.")

    st.markdown('<div class="step"><b>4</b> Data</div>', unsafe_allow_html=True)
    c = st.columns(2)
    if c[0].button("Clear saved designs", use_container_width=True):
        st.session_state["lib"] = {}
        st.success("Library cleared.")
    if c[1].button("Reset settings to defaults", use_container_width=True):
        st.session_state["settings"] = dict(DEFAULTS)
        st.rerun()

    set_panel(kv_panel("In effect", [("Circuit", KINDS[s["kind"]]), ("Priority", GOALS[s["goal"]]), ("Width", f'{s["width"]}-bit'),
                                     ("Vectors", s["vectors"]), ("Ranking", s["method"]),
                                     ("Cell data", st.session_state.get("lib_name") or "Illustrative")]) + default_panel("settings"))
