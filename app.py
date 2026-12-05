"""BitForge application shell: sidebar navigation, top bar, page area and info panel.

Run with:  python -m streamlit run app.py"""
import html

import streamlit as st

import gate
import theme
from ui import account, assistant, common, explorer, feedback, home, learn, library, settings, system, workspace

st.set_page_config(page_title="BitForge", page_icon="\U0001F537", layout="wide", initial_sidebar_state="expanded")

theme.apply()
user = gate.require_login()   # BitForge gateway access check; stops the script when not signed in
theme.fx()

STAFF = user.get("role") in ("Admin", "Developer")
NAV = [
    ("Workspace", [("home", "Overview", "space_dashboard"), ("explorer", "Architecture explorer", "analytics"),
                   ("workspace", "Custom design", "memory"), ("library", "Library", "folder_open")]),
    ("Resources", [("assistant", "Assistant", "smart_toy"), ("learn", "Learn", "menu_book"), ("feedback", "Feedback", "rate_review")]),
    ("Account", [("settings", "Settings", "settings"), ("account", "Account", "account_circle")]
     + ([("system", "System", "monitor_heart")] if STAFF else [])),
]
VIEWS = {"home": home, "explorer": explorer, "workspace": workspace, "library": library, "assistant": assistant,
         "learn": learn, "feedback": feedback, "settings": settings, "account": account, "system": system}
TITLES = {key: title for _, items in NAV for key, title, _ in items}

page = st.session_state.setdefault("page", "home")
if page not in TITLES:
    page = st.session_state["page"] = "home"


def toggle_panel():
    st.session_state["panel_open"] = not st.session_state.get("panel_open", True)


def ask_explain():
    """Open the assistant with a request to explain the page the user is looking at."""
    s = st.session_state
    target = s.get("page")
    if target == "assistant":
        target = s.get("explain_page") or "home"
    s["explain_page"] = target
    s["assistant_seed"] = f"Explain what I am looking at on the {TITLES.get(target, target)} page."
    common.go("assistant")


# ---------- sidebar ----------
with st.sidebar:
    st.markdown('<div class="bf-brand"><div class="bf-logo">%s</div><div><div class="bf-name">BitForge</div>'
                '<div class="bf-tag">arithmetic circuit analysis</div></div></div>' % theme.LOGO, unsafe_allow_html=True)
    for group, items in NAV:
        st.markdown(f'<div class="bf-navh">{group}</div>', unsafe_allow_html=True)
        for key, title, icon in items:
            st.button(title, key=f"nav_{key}", icon=f":material/{icon}:", use_container_width=True,
                      type="primary" if key == page else "secondary", on_click=common.go, args=(key,))
    name = user.get("name") or "User"
    initials = "".join(w[0] for w in name.split()[:2]).upper()
    st.markdown(f'<div class="bf-user"><div class="bf-avatar">{html.escape(initials)}</div><div><div class="n">{html.escape(name)}</div>'
                f'<div class="r">{html.escape(user.get("role", ""))}</div></div></div>', unsafe_allow_html=True)
    if not user.get("dev"):
        st.button("Sign out", key="nav_signout", icon=":material/logout:", use_container_width=True, on_click=gate._sign_out)
    st.markdown('<div class="bf-ver">BitForge &middot; engine arithsim 0.1</div>', unsafe_allow_html=True)

# ---------- top bar ----------
panel_open = st.session_state.setdefault("panel_open", True)
bar = st.columns([5, 1.5, 1.6, 1.3, 1.2])
bar[0].markdown(f'<div class="bf-crumb">BitForge / <b>{TITLES[page]}</b></div>', unsafe_allow_html=True)
bar[1].button("Ask AI", key="top_ai", icon=":material/auto_awesome:", use_container_width=True, on_click=ask_explain)
with bar[2].popover("Feedback", icon=":material/rate_review:", use_container_width=True):
    feedback.form("pop", page, user)
bar[3].button("Panel", key="top_info", icon=":material/right_panel_open:" if not panel_open else ":material/right_panel_close:",
              use_container_width=True, on_click=toggle_panel)
with bar[4].popover("Help", icon=":material/help:", use_container_width=True):
    st.markdown("**Navigation**  \n- Sidebar: switch pages  \n- Info panel: context for the current page  \n\n"
                "**Quick tips**  \n- Pick a circuit, a priority and a width in the Architecture explorer  \n"
                "- Save verified custom designs to the Library to compare them  \n- Load a Liberty file in Settings for real cell data  \n"
                "- Ask AI explains what is on screen")
    st.button("Open Learn", key="help_learn", on_click=common.go, args=("learn",), use_container_width=True)

# ---------- page area and info panel ----------
st.session_state["panel"] = None
st.session_state["context"] = None
if panel_open:
    main, side = st.columns([5, 2], gap="large")
else:
    main, side = st.container(), None
with main:
    VIEWS[page].render()
if st.session_state.get("context"):
    st.session_state.setdefault("ctx_store", {})[page] = st.session_state["context"]
if side is not None:
    with side:
        theme.panel(st.session_state.get("panel") or common.default_panel(page))
        if page != "assistant":
            st.button("Explain this page", key="panel_ai", icon=":material/auto_awesome:", use_container_width=True, on_click=ask_explain)
theme.footer()
