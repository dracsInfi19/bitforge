"""System page (Admin and Developer): environment details and an engine self-test."""
import sys

import pandas as pd
import streamlit as st

import config
import feedback
import gate
from arithsim import designs
from arithsim.metrics import verify
from ui.common import default_panel, kv_panel, page_header, set_panel


def selftest():
    rows = []
    for kind in designs.KINDS:
        for n in ([0] if kind == "cmp" else [4, 8]):
            for arch in designs.archs(kind, approx=True):
                if kind == "mul_s" and n % 2:
                    continue
                nl = designs.build(kind, arch, n)
                if nl.approx:
                    continue
                ok, tested, bad = verify(nl, 1500)
                rows.append(dict(Circuit=kind, Architecture=arch, Width=n or "-", Vectors=tested, Status="pass" if ok else f"FAIL ({bad})"))
    return rows


def render():
    user = st.session_state.get(gate.USER_KEY) or {"role": "Developer", "dev": True}
    page_header("System", "Environment details and engine diagnostics.")
    if user.get("role") not in ("Admin", "Developer"):
        st.warning("This page is available to Admin and Developer accounts.")
        return
    env = [("Python", sys.version.split()[0]), ("Streamlit", getattr(st, "__version__", "unknown")),
           ("Access check", "disabled (local)" if gate._setting("BITFORGE_AUTH").lower() == "off" else "BitForge gateway"),
           ("Gateway", gate._setting("GATEWAY_URL") or "-"), ("Signed in role", user.get("role")),
           ("Assistant engine", "Built-in knowledge base" if not config.ai_provider()[0] else f"{config.ai_provider()[0]}: {config.ai_provider()[2]}"),
           ("Feedback storage", "Supabase table" if feedback.configured() else "Session only (not configured)")]
    st.markdown(kv_panel("Environment", env), unsafe_allow_html=True)

    st.markdown("##### Engine self-test")
    st.caption("Builds every built-in design at small widths and compares it with its golden model.")
    if st.button("Run engine self-test", type="primary"):
        with st.spinner("Verifying designs..."):
            st.session_state["selftest"] = selftest()
    res = st.session_state.get("selftest")
    if res:
        failed = [r for r in res if r["Status"] != "pass"]
        (st.error if failed else st.success)(f"{len(res) - len(failed)} of {len(res)} designs match the golden model.")
        st.dataframe(pd.DataFrame(res), hide_index=True)
    set_panel(default_panel("system"))
