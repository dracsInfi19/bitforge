"""Unit tests for the model providers (Gemini, Anthropic routing) and provider selection (no network needed).
Run:  python tests/providers_test.py"""
import os, sys
sys.path.insert(0, os.getcwd())
for k in ("GEMINI_API_KEY", "GEMINI_MODEL", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "ASSISTANT_PROVIDER"):
    os.environ.pop(k, None)

import config
from arithsim import assistant as A, providers as P

results = []
def check(name, cond):
    results.append(bool(cond)); print(("ok    " if cond else "FAIL  ") + name)

class Resp:
    def __init__(self, code, data=None, bad_json=False): self.status_code, self._d, self._bad = code, data, bad_json
    def json(self):
        if self._bad: raise ValueError("bad json")
        return self._d

calls = []
def fake_post(ok=True, code=200, data=None, bad_json=False):
    def post(url, headers=None, json=None, timeout=None):
        calls.append(dict(url=url, headers=headers, json=json, timeout=timeout))
        if not ok: raise P.requests.RequestException("down")
        return Resp(code, data, bad_json)
    return post

GOOD = {"candidates": [{"content": {"parts": [{"text": "Gemini reply."}]}}]}
ctx = "Circuit: 16-bit Adders.\n1. Kogge-Stone: delay 120 ps"

# ---- Gemini request and response ----
P.requests.post = fake_post(data=GOOD)
reply, label = P.answer("What is PDP?", [], ctx, "explorer", "gemini", "g-key", "")
c = calls[-1]
check("Gemini reply returned with engine label", reply == "Gemini reply." and label == f"AI model ({P.GEMINI_DEFAULT_MODEL})")
check("request goes to the model's generateContent endpoint", c["url"] == P.GEMINI_URL.format(model=P.GEMINI_DEFAULT_MODEL) and c["url"].endswith(":generateContent"))
check("API key is sent in a header and never in the URL", c["headers"]["x-goog-api-key"] == "g-key" and "g-key" not in c["url"])
check("system instruction carries page, context and notes", all(t in c["json"]["systemInstruction"]["parts"][0]["text"] for t in ("Architecture explorer", "Kogge-Stone", "PDP")))
check("system instruction forbids inventing numbers", "Never invent measurements" in c["json"]["systemInstruction"]["parts"][0]["text"])
check("output length is capped and a timeout is set", c["json"]["generationConfig"]["maxOutputTokens"] == P.GEMINI_MAX_TOKENS and c["timeout"] == A.TIMEOUT_S)
check("last content is the user question", c["json"]["contents"][-1] == {"role": "user", "parts": [{"text": "What is PDP?"}]})

hist = [{"role": "assistant", "content": "stale"}, {"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}]
P.answer("q2", hist, "", "", "gemini", "g-key", "gemini-test-1")
body = calls[-1]["json"]
roles = [m["role"] for m in body["contents"]]
check("assistant turns are sent as 'model', starting with a user turn", roles == ["user", "model", "user"])
check("custom model name is used in the URL", calls[-1]["url"].startswith("https://generativelanguage.googleapis.com/v1beta/models/gemini-test-1:"))

P.requests.post = fake_post(data={"candidates": [{"content": {"parts": [{"text": "hidden", "thought": True}, {"text": "Part one. "}, {"text": "Part two."}]}}]})
check("reasoning parts are skipped and text parts joined", P.answer("x", [], "", "", "gemini", "k")[0] == "Part one. Part two.")

for label_, post in (("network error", fake_post(ok=False)), ("HTTP 429", fake_post(code=429, data={})), ("HTTP 400", fake_post(code=400, data={})),
                     ("blocked prompt (no candidates)", fake_post(data={"promptFeedback": {"blockReason": "SAFETY"}})),
                     ("empty text", fake_post(data={"candidates": [{"content": {"parts": []}}]})), ("unreadable JSON", fake_post(bad_json=True))):
    P.requests.post = post
    reply, lab = P.answer("What is PDP?", [], "", "", "gemini", "k")
    check(f"falls back to the knowledge base on {label_}", "energy" in reply.lower() and "unavailable" in lab)

n = len(calls); P.requests.post = fake_post(data=GOOD)
reply, lab = P.answer("What is PDP?", [], "", "", "gemini", "k", "../evil?x=1")
check("invalid model names are rejected without a request", len(calls) == n and "unavailable" in lab)

# ---- routing ----
P.requests.post = fake_post(data={"content": [{"type": "text", "text": "Claude reply."}]})
reply, lab = P.answer("What is PDP?", [], "", "", "anthropic", "sk-test", "")
check("anthropic provider uses the Messages API", reply == "Claude reply." and calls[-1]["url"] == A.API_URL and lab == f"AI model ({A.DEFAULT_MODEL})")
n = len(calls)
check("no provider means no model call", P.answer("what is pdp", [], "", "", "", "", "")[1] == "Built-in knowledge base" and len(calls) == n)
check("provider without a key means no model call", P.answer("what is pdp", [], "", "", "gemini", "", "")[1] == "Built-in knowledge base" and len(calls) == n)
check("question length is capped for Gemini", (P.requests.__setattr__("post", fake_post(data=GOOD)) or True) and
      (P.answer("x" * 5000, [], "", "", "gemini", "k") and len(calls[-1]["json"]["contents"][-1]["parts"][0]["text"]) <= A.MAX_QUESTION))

# ---- provider selection ----
check("no keys: knowledge base only", config.ai_provider() == ("", "", ""))
os.environ["ANTHROPIC_API_KEY"] = "ant"
check("only an Anthropic key selects Anthropic", config.ai_provider() == ("anthropic", "ant", A.DEFAULT_MODEL))
os.environ["GEMINI_API_KEY"] = "gem"
check("Gemini is preferred when both keys exist", config.ai_provider() == ("gemini", "gem", P.GEMINI_DEFAULT_MODEL))
os.environ["ASSISTANT_PROVIDER"] = "anthropic"
check("ASSISTANT_PROVIDER chooses explicitly", config.ai_provider()[0] == "anthropic")
os.environ["ASSISTANT_PROVIDER"] = "gemini"; os.environ.pop("GEMINI_API_KEY")
check("an explicit provider without a key falls back to the other", config.ai_provider()[0] == "anthropic")
os.environ["GEMINI_API_KEY"] = "gem"; os.environ["GEMINI_MODEL"] = "gemini-custom"; os.environ["ASSISTANT_PROVIDER"] = "nonsense"
check("model names come from settings; unknown provider setting is ignored", config.ai_provider() == ("gemini", "gem", "gemini-custom"))
sys.exit(0 if all(results) else 1)
