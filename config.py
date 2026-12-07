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


def ai_provider():
    """(provider, api_key, model) for the assistant. provider is 'gemini', 'anthropic' or '' (built-in knowledge base only).

    Gemini is preferred when both keys exist; ASSISTANT_PROVIDER=anthropic (or gemini) chooses explicitly."""
    from arithsim import assistant, providers
    keys = {"gemini": get("GEMINI_API_KEY"), "anthropic": get("ANTHROPIC_API_KEY")}
    models = {"gemini": get("GEMINI_MODEL") or providers.GEMINI_DEFAULT_MODEL,
              "anthropic": get("ANTHROPIC_MODEL") or assistant.DEFAULT_MODEL}
    order = ["gemini", "anthropic"]
    preferred = get("ASSISTANT_PROVIDER").lower()
    if preferred in order:
        order.remove(preferred)
        order.insert(0, preferred)
    for name in order:
        if keys[name]:
            return name, keys[name], models[name]
    return "", "", ""
