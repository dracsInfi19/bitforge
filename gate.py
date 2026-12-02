"""Access check for the BitForge app.

The app is opened from the BitForge gateway (login / visitor entry). The gateway sends the browser here with a
short-lived handoff token in the URL (?t=...). This module validates the token against the gateway's /api/me
endpoint, keeps the result in the Streamlit session, and removes the token from the URL.

Configuration (environment variable or Streamlit secret):
    GATEWAY_URL     base URL of the gateway, e.g. https://bitforge-gateway.vercel.app
    BITFORGE_AUTH   set to "off" for local development only (skips the check)

If GATEWAY_URL is missing and BITFORGE_AUTH is not "off", the app stays locked (fails closed).
"""
import os
import re
import time

import requests
import streamlit as st

USER_KEY = "bf_user"
SIGNED_OUT_KEY = "bf_signed_out"
SESSION_SECONDS = 8 * 3600      # same lifetime as a gateway session
REQUEST_TIMEOUT_S = 8


def _setting(name):
    """Read a setting from the environment first, then from Streamlit secrets."""
    value = os.environ.get(name)
    if value:
        return value.strip()
    try:
        return str(st.secrets.get(name, "")).strip()
    except Exception:
        return ""


def _verify(gateway, token):
    """Ask the gateway whether the token is valid. Returns (user_dict, None) or (None, message)."""
    try:
        r = requests.get(gateway + "/api/me", headers={"Authorization": "Bearer " + token},
                         timeout=REQUEST_TIMEOUT_S)
    except requests.RequestException:
        return None, "The sign-in service could not be reached. Try again in a moment."
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code == 200 and data.get("ok"):
        return {
            "id": str(data.get("userId") or ""),
            "role": str(data.get("role") or "Visitor"),
            "name": str(data.get("name") or data.get("userId") or ""),
            "email": str(data.get("email") or ""),
            "category": str(data.get("category") or ""),
            "verified_at": time.time(),
        }, None
    if r.status_code == 401:
        return None, "The sign-in link is invalid or has expired."
    return None, "The sign-in service returned an error (HTTP %d)." % r.status_code


def _blocked(title, text, url=None, label="Open BitForge sign-in"):
    st.markdown("### " + title)
    st.write(text)
    if url:
        st.link_button(label, url, type="primary")
    st.stop()


def require_login():
    """Return the signed-in user dict, or stop the script with a sign-in prompt."""
    if _setting("BITFORGE_AUTH").lower() == "off":
        return {"id": "local", "role": "Developer", "name": "Local developer", "dev": True}

    gateway = _setting("GATEWAY_URL").rstrip("/")
    if not gateway:
        _blocked("Configuration error",
                 "GATEWAY_URL is not set. Add it as an environment variable or a Streamlit secret "
                 "(set BITFORGE_AUTH=off to run locally without the gateway).")

    user = st.session_state.get(USER_KEY)
    if user and time.time() - user.get("verified_at", 0) > SESSION_SECONDS:
        user = None
        st.session_state.pop(USER_KEY, None)

    error = None
    token = st.query_params.get("t")
    if token:
        verified, error = _verify(gateway, str(token))
        st.query_params.clear()                      # keep the token out of the address bar and history
        if verified:
            user, error = verified, None
            st.session_state[USER_KEY] = user
            st.session_state.pop(SIGNED_OUT_KEY, None)

    if user:
        return user

    if st.session_state.get(SIGNED_OUT_KEY):
        _blocked("Signed out", "You have been signed out of BitForge.", gateway + "/?signout=1", "Sign in again")
    _blocked("Sign-in required",
             error or "This app opens from the BitForge sign-in page. Continue there to enter.",
             gateway + "/")


def _sign_out():
    st.session_state.pop(USER_KEY, None)
    st.session_state[SIGNED_OUT_KEY] = True


def render_user_bar(user):
    """Compact 'signed in as' row with a sign-out button (hidden in local dev mode)."""
    if user.get("dev"):
        return
    label = re.sub(r"[^\w\s.@'\-]", "", user.get("name") or user.get("id") or "")[:60]
    left, right = st.columns([3, 2])
    left.caption("Signed in as %s · %s" % (label, user.get("role", "")))
    right.button("Sign out", on_click=_sign_out, use_container_width=True)
