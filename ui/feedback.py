"""Feedback: a compact form (used in the top-bar popover) and the Feedback page."""
import time

import pandas as pd
import streamlit as st

import feedback
from ui.common import default_panel, kv_panel, page_header, set_panel

RATINGS = [1, 2, 3, 4, 5]


def _send(prefix, page, user):
    s = st.session_state
    rating = s.get(f"{prefix}_rating")
    category = s.get(f"{prefix}_cat") or feedback.CATEGORIES[0]
    message = (s.get(f"{prefix}_msg") or "").strip()
    sent = s.setdefault("fb_sent", [])
    if len(sent) >= feedback.MAX_PER_SESSION:
        s["fb_flash"] = ("error", "The feedback limit for this session has been reached.", time.time())
        return
    ok, error = feedback.validate(rating, category, message)
    if not ok:
        s["fb_flash"] = ("error", error, time.time())
        return
    status, text = feedback.submit(dict(rating=rating, category=category, message=message, page=page), user)
    if status == "error":
        s["fb_flash"] = (status, text, time.time())
        return                                     # keep the typed text so the user can retry
    sent.insert(0, dict(Time=time.strftime("%H:%M:%S"), Page=page, Rating="\u2605" * rating if rating else "-",
                        Topic=category, Comment=message[:80], Status="sent" if status == "saved" else "session only"))
    s["fb_flash"] = (status, text, time.time())
    s[f"{prefix}_msg"], s[f"{prefix}_rating"] = "", None


def form(prefix, page, user):
    st.segmented_control("How useful is this page?", RATINGS, format_func=lambda n: "\u2605" * n, key=f"{prefix}_rating")
    st.selectbox("Topic", feedback.CATEGORIES, key=f"{prefix}_cat")
    st.text_area("Comments", key=f"{prefix}_msg", max_chars=feedback.MAX_LEN, height=110,
                 placeholder="What worked, what did not, what you expected to see")
    st.button("Send feedback", key=f"{prefix}_send", type="primary", use_container_width=True,
              on_click=_send, args=(prefix, page, user))
    flash = st.session_state.get("fb_flash")
    if flash and time.time() - flash[2] < 15:
        {"saved": st.success, "local": st.info, "error": st.error}[flash[0]](flash[1])


def render():
    user = st.session_state.get("bf_user") or {"name": "Local developer", "role": "Developer"}
    page_header("Feedback", "Rate the application and tell us what to improve.")
    form("page", st.session_state.get("explain_page") or "feedback", user)
    st.markdown("##### Sent in this session")
    sent = st.session_state.get("fb_sent", [])
    if sent:
        st.dataframe(pd.DataFrame(sent), hide_index=True)
    else:
        st.markdown('<div class="bf-empty">Nothing sent yet.</div>', unsafe_allow_html=True)
    st.caption("Feedback is stored with the name, email and role from your BitForge sign-in so it can be followed up. "
               "Do not include sensitive information.")
    set_panel(kv_panel("Feedback", [("Storage", "Supabase table" if feedback.configured() else "Session only"),
                                    ("Sent this session", f"{len(sent)} of {feedback.MAX_PER_SESSION}"),
                                    ("Comment limit", f"{feedback.MAX_LEN} characters")]) + default_panel("feedback"))
