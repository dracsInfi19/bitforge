"""Unit tests for the assistant engine, feedback storage and settings lookup (no network, no browser needed).
Run:  python tests/assistant_test.py"""
import os, sys, types
sys.path.insert(0, os.getcwd())
for k in ("SUPABASE_URL", "SUPABASE_ANON_KEY"):
    os.environ.pop(k, None)

import config, feedback
from arithsim import assistant as A

results = []
def check(name, cond):
    results.append(bool(cond)); print(("ok    " if cond else "FAIL  ") + name)

class Resp:
    def __init__(self, code, data=None): self.status_code, self._d = code, data
    def json(self): return self._d

calls = []
def fake_post(ok=True, code=200, data=None):
    def post(url, headers=None, json=None, timeout=None):
        calls.append(dict(url=url, headers=headers, json=json, timeout=timeout))
        if not ok: raise A.requests.RequestException("down")
        return Resp(code, data if data is not None else {"content": [{"type": "text", "text": "Model reply."}]})
    return post

# ---- knowledge base and retrieval ----
check("knowledge base covers metrics, architectures and notes", len(A.knowledge()) > 80)
check("retrieval finds PDP", A.retrieve("What is PDP?")[0][0].startswith("PDP"))
check("retrieval finds Kogge-Stone", "Kogge-Stone" in A.retrieve("tell me about kogge stone adder")[0][0])
check("retrieval returns nothing for unrelated text", A.retrieve("zzzz qqqq") == [])

# ---- built-in answerer ----
ctx = "Circuit: 16-bit Adders. Priority: speed.\nTop designs:\n1. Kogge-Stone: delay 120 ps, area 310 um2, power 45 uW, score 0.91"
r = A.offline_answer("Explain what I am looking at on the Architecture explorer page.", ctx, "explorer")
check("explain uses page description and context", "Architecture explorer" in r and "Kogge-Stone" in r)
check("explain adds definitions of terms on screen", "**Delay (ps)**" in r and "**Power (uW)**" in r)
check("explain works without context", "Home" not in A.offline_answer("what am i looking at", "", "home") and "Overview" in A.offline_answer("what am i looking at", "", "home"))
r = A.offline_answer("Compare Kogge-Stone and Brent-Kung")
check("comparison names both designs", "Kogge-Stone" in r and "Brent-Kung" in r and "versus" in r)
check("term question answered from notes", "energy" in A.offline_answer("what is pdp").lower())
check("unknown question gets guidance", "could not find" in A.offline_answer("zzzz qqqq"))
check("empty question handled", "Ask a question" in A.offline_answer("   "))
check("architecture finder keeps order", [k for k, _ in A.find_archs("brent-kung versus kogge stone")] == ["brent_kung", "kogge_stone"])

# ---- model call ----
A.requests.post = fake_post()
reply, eng = A.answer("What is PDP?", [], ctx, "explorer", api_key="sk-test", model="")
check("model reply returned with engine label", reply == "Model reply." and "AI model" in eng and A.DEFAULT_MODEL in eng)
c = calls[-1]
check("request goes to the Messages API with key in header", c["url"] == A.API_URL and c["headers"]["x-api-key"] == "sk-test" and c["headers"]["anthropic-version"] == A.API_VERSION)
check("request caps output tokens and sets a timeout", c["json"]["max_tokens"] == A.MAX_TOKENS and c["timeout"] == A.TIMEOUT_S)
check("system prompt carries page, context and notes", "Architecture explorer" in c["json"]["system"] and "Kogge-Stone" in c["json"]["system"] and "PDP" in c["json"]["system"])
check("system prompt forbids inventing numbers", "Never invent measurements" in c["json"]["system"])
check("last message is the user question", c["json"]["messages"][-1] == {"role": "user", "content": "What is PDP?"})

hist = [{"role": "assistant", "content": "stale"}, {"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}, {"role": "user", "content": "q2"}]
msgs = A.build_messages(hist, "q3")
check("history starts with a user turn and roles alternate", msgs[0]["role"] == "user" and all(msgs[i]["role"] != msgs[i + 1]["role"] for i in range(len(msgs) - 1)))
check("consecutive user turns are merged", msgs[-1]["role"] == "user" and "q2" in msgs[-1]["content"] and "q3" in msgs[-1]["content"])
check("history is trimmed", len(A.build_messages([{"role": "user", "content": str(i)} for i in range(40)], "x")) <= A.HISTORY_MESSAGES + 1)
check("question length is capped", len(A.answer("x" * 5000, [], api_key="k")[0]) > 0 and len(calls[-1]["json"]["messages"][-1]["content"]) <= A.MAX_QUESTION)

for label, post in (("network error", fake_post(ok=False)), ("HTTP 500", fake_post(code=500, data={})), ("empty content", fake_post(data={"content": []}))):
    A.requests.post = post
    reply, eng = A.answer("What is PDP?", [], "", "", api_key="sk-test")
    check(f"falls back to the knowledge base on {label}", "energy" in reply.lower() and "unavailable" in eng)
A.requests.post = fake_post()
check("no key means no model call", (lambda n: (A.answer("what is pdp", [])[1] == "Built-in knowledge base") and len(calls) == n)(len(calls)))

# ---- feedback ----
check("valid feedback accepted", feedback.validate(4, "Bug report", "x")[0] and feedback.validate(None, "General", "text")[0] and feedback.validate(5, "General", "")[0])
check("empty feedback rejected", not feedback.validate(None, "General", "  ")[0])
check("unknown topic rejected", not feedback.validate(3, "Other", "x")[0])
check("bad rating rejected", not feedback.validate(9, "General", "x")[0])
check("over-long comment rejected", not feedback.validate(3, "General", "x" * (feedback.MAX_LEN + 1))[0])
user = {"name": "Asha K", "email": "a@b.co", "role": "Visitor"}
entry = dict(rating=4, category="General", message="  Useful.  ", page="explorer")
check("unconfigured storage keeps the entry locally", feedback.submit(entry, user)[0] == "local")
os.environ["SUPABASE_URL"], os.environ["SUPABASE_ANON_KEY"] = "https://x.supabase.co/", "sb_publishable_test"
calls.clear(); feedback.requests.post = fake_post(code=201, data={})
status, _ = feedback.submit(entry, user); c = calls[-1]
check("saved entry is posted to the feedback table", status == "saved" and c["url"] == "https://x.supabase.co/rest/v1/feedback")
check("row carries user, rating, trimmed message and page", c["json"] == dict(name="Asha K", email="a@b.co", role="Visitor", category="General", rating=4, message="Useful.", page="explorer"))
check("publishable key is sent in apikey only", c["headers"]["apikey"] == "sb_publishable_test" and "Authorization" not in c["headers"] and c["headers"]["Prefer"] == "return=minimal")
os.environ["SUPABASE_ANON_KEY"] = "eyJ.legacy"; feedback.submit(entry, user)
check("legacy JWT key also sets Authorization", calls[-1]["headers"].get("Authorization") == "Bearer eyJ.legacy")
feedback.requests.post = fake_post(code=401, data={}); check("HTTP error reported", feedback.submit(entry, user)[0] == "error")
feedback.requests.post = fake_post(ok=False); check("network error reported", feedback.submit(entry, user)[0] == "error")

# ---- settings lookup ----
os.environ["BF_TEST_SETTING"] = " value "
check("environment setting is read and trimmed", config.get("BF_TEST_SETTING") == "value")
check("missing setting returns the default", config.get("BF_MISSING", "dflt") == "dflt")
sys.exit(0 if all(results) else 1)
