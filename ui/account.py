"""Account page: identity from the BitForge gateway, session lifetime and sign-out."""
import html
import time

import streamlit as st

import gate
from ui.common import default_panel, kv_panel, page_header, set_panel


def render():
    user = st.session_state.get(gate.USER_KEY) or {"name": "Local developer", "role": "Developer", "dev": True}
    page_header("Account", "Identity and session details from the BitForge sign-in.")
    initials = "".join(w[0] for w in (user.get("name") or "?").split()[:2]).upper()
    st.markdown(f'<div class="bf-hello" style="display:flex;gap:18px;align-items:center"><div class="bf-avatar" style="width:58px;height:58px;font-size:1.1rem">'
                f'{html.escape(initials)}</div><div><div class="t">{html.escape(user.get("name") or "")}</div>'
                f'<div class="s">{html.escape(user.get("role", ""))}</div></div></div>', unsafe_allow_html=True)

    rows = [("Name", user.get("name") or "-"), ("Email", user.get("email") or "-"), ("Category", user.get("category") or "-"),
            ("Role", user.get("role") or "-"), ("User ID", user.get("id") or "-")]
    st.markdown(kv_panel("Profile", rows), unsafe_allow_html=True)

    started = user.get("verified_at")
    if user.get("dev") or not started:
        sess = [("Mode", "Local development (gateway check disabled)")]
    else:
        left = max(0, int(gate.SESSION_SECONDS - (time.time() - started)))
        sess = [("Signed in", time.strftime("%H:%M", time.localtime(started))), ("Time left", f"{left // 3600} h {left % 3600 // 60} min")]
    st.markdown(kv_panel("Session", sess), unsafe_allow_html=True)
    if not user.get("dev"):
        st.button("Sign out", icon=":material/logout:", on_click=gate._sign_out)
    set_panel(default_panel("account"))
