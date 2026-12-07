"""Assistant page: chat about the results on screen, metrics and architectures."""
import streamlit as st

import config
from arithsim import assistant as engine
from arithsim import providers
from ui.common import default_panel, kv_panel, note_panel, page_header, set_panel

SUGGESTIONS = ["Explain what I am looking at", "What do delay, area and power mean?", "Compare Kogge-Stone and Brent-Kung",
               "Why can a design be Pareto-optimal without ranking first?", "How is power estimated?"]
DEFAULT_LIMIT = 30


def _seed(text):
    st.session_state["assistant_seed"] = text


PROVIDER_NAMES = {"gemini": "Google Gemini", "anthropic": "Anthropic Claude", "": "-"}


def _limits():
    provider, key, model = config.ai_provider()
    try:
        limit = int(config.get("ASSISTANT_MAX_REQUESTS") or DEFAULT_LIMIT)
    except ValueError:
        limit = DEFAULT_LIMIT
    return provider, key, model, limit


def render():
    s = st.session_state
    provider, key, model, limit = _limits()
    chat = s.setdefault("chat", [])
    used = s.get("ai_used", 0)
    page = s.get("explain_page") or ""
    store = s.get("ctx_store", {})
    context = store.get(page) or (list(store.values())[-1] if store else "")
    page_title = engine.PAGES.get(page, ("", ""))[0]

    page_header("Assistant", "Ask what a result, chart or metric means. Answers use the figures currently shown in the application.")
    st.markdown(f'<span class="pill {"good" if key else "warn"}">{"AI model: " + model if key else "Built-in knowledge base"}</span>'
                f'<span class="muted">{"Context: " + page_title if page_title else "Open a page and choose Ask AI to share what is on screen"}</span>',
                unsafe_allow_html=True)
    if key:
        st.caption(f"With an AI model enabled, your question and the figures on the page are sent to {PROVIDER_NAMES[provider]}.")
    cols = st.columns(len(SUGGESTIONS))
    for i, (col, text) in enumerate(zip(cols, SUGGESTIONS)):
        col.button(text, key=f"sug_{i}", use_container_width=True, on_click=_seed, args=(text,))

    for m in chat:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("engine"):
                st.caption(m["engine"])

    typed = st.chat_input("Ask about the results, metrics or architectures")
    prompt = (typed or s.pop("assistant_seed", None) or "").strip()[:engine.MAX_QUESTION]
    if prompt:
        with st.chat_message("user"):
            st.markdown(prompt)
        if key and used >= limit:
            reply, label = ("The AI request limit for this session has been reached. The built-in knowledge base is still available: "
                            "start a new session to use the model again."), "limit"
        else:
            with st.spinner("Thinking..."):
                reply, label = providers.answer(prompt, chat, context, page, provider, key, model)
            if key and label.startswith("AI model"):
                s["ai_used"] = used + 1
        chat.append({"role": "user", "content": prompt})
        chat.append({"role": "assistant", "content": reply, "engine": label})
        with st.chat_message("assistant"):
            st.markdown(reply)
            st.caption(label)
    if chat:
        st.button("Clear conversation", on_click=lambda: s.update(chat=[]))

    lines = [ln for ln in context.splitlines() if ln.strip()][:7]
    set_panel(kv_panel("Assistant", [("Engine", "AI model" if key else "Knowledge base"), ("Provider", PROVIDER_NAMES[provider]), ("Model", model if key else "-"),
                                     ("AI requests", f"{used} of {limit}" if key else "not used"), ("Messages", len(chat))])
              + (note_panel("Shared context", lines) if lines else default_panel("assistant")))
