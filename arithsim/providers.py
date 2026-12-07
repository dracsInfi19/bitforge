"""Model providers for the assistant: Google Gemini and Anthropic.

answer() is the single entry point used by the UI. It calls the selected provider and falls back to the built-in knowledge base
if the call fails, so the assistant always replies."""
import re

import requests

from . import assistant as base

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_DEFAULT_MODEL = "gemini-3.5-flash"
GEMINI_MAX_TOKENS = 2048          # includes any internal reasoning tokens of the model
_MODEL_OK = re.compile(r"[A-Za-z0-9._-]{1,64}")


def gemini_body(question, history, context, page):
    """Request body: system instruction with page context and notes, alternating user/model turns."""
    contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                for m in base.build_messages(history, question)]
    return {"systemInstruction": {"parts": [{"text": base.build_system(question, context, page)}]},
            "contents": contents, "generationConfig": {"maxOutputTokens": GEMINI_MAX_TOKENS}}


def gemini_answer(question, history, context, page, api_key, model=GEMINI_DEFAULT_MODEL):
    model = model or GEMINI_DEFAULT_MODEL
    if not _MODEL_OK.fullmatch(model):
        raise base.AssistantError("invalid model name")
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}       # key in a header, never in the URL
    try:
        r = requests.post(GEMINI_URL.format(model=model), headers=headers,
                          json=gemini_body(question, history, context, page), timeout=base.TIMEOUT_S)
    except requests.RequestException as e:
        raise base.AssistantError("model service unreachable") from e
    if r.status_code != 200:
        raise base.AssistantError(f"model service returned HTTP {r.status_code}")
    try:
        parts = (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts", [])
    except ValueError as e:
        raise base.AssistantError("unreadable response") from e
    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    if not text:
        raise base.AssistantError("empty or blocked response")
    return text


def answer(question, history, context="", page="", provider="", api_key="", model=""):
    """Return (reply_text, engine_label). provider is 'gemini', 'anthropic' or '' (knowledge base only)."""
    question = (question or "").strip()[:base.MAX_QUESTION]
    if provider == "gemini" and api_key:
        name = model or GEMINI_DEFAULT_MODEL
        try:
            return gemini_answer(question, history, context, page, api_key, name), f"AI model ({name})"
        except Exception:
            return base.offline_answer(question, context, page), "Built-in knowledge base (the AI model was unavailable)"
    if provider == "anthropic" and api_key:
        return base.answer(question, history, context, page, api_key, model)
    return base.offline_answer(question, context, page), "Built-in knowledge base"
