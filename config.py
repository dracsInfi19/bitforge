"""Read a setting from the environment first, then from Streamlit secrets."""
import os


def get(name, default=""):
    value = os.environ.get(name)
    if value:
        return value.strip()
    try:
        import streamlit as st
        return str(st.secrets.get(name, default)).strip()
    except Exception:
        return default
