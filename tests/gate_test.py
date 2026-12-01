"""Unit tests for gate.py using stand-ins for streamlit and the gateway (no network, no browser needed).
Run:  python tests/gate_test.py"""
import os, sys, time, types, importlib
sys.path.insert(0, os.getcwd())

class Stop(Exception):
    pass

class Params(dict):
    def clear(self): super().clear(); self.cleared = True

class FakeSt:
    def __init__(self, params=None, state=None):
        self.query_params = Params(params or {}); self.session_state = dict(state or {})
        self.secrets = {}; self.out = []; self.links = []
    def markdown(self, t, **k): self.out.append(t)
    def write(self, t, **k): self.out.append(t)
    def link_button(self, label, url, **k): self.links.append((label, url))
    def stop(self): raise Stop()

class Resp:
    def __init__(self, code, data): self.status_code, self._d = code, data
    def json(self):
        if self._d is None: raise ValueError("no json")
        return self._d

def load(st, get):
    fake_requests = types.ModuleType("requests")
    class RequestException(Exception): pass
    fake_requests.RequestException = RequestException
    fake_requests.get = get
    sys.modules["streamlit"] = st; sys.modules["requests"] = fake_requests
    sys.modules.pop("gate", None)
    return importlib.import_module("gate")

GW = "https://gw.example"
OK = Resp(200, {"ok": True, "userId": "visitor:1", "role": "Visitor", "name": "Asha K", "email": "a@b.co", "category": "Student"})
calls = []
def good_get(url, headers=None, timeout=None): calls.append((url, headers)); return OK

def blocked(gate, st):
    try:
        gate.require_login()
    except Stop:
        return True
    return False

results = []
def check(name, cond):
    results.append(cond); print(("ok    " if cond else "FAIL  ") + name)

for k in ("BITFORGE_AUTH", "GATEWAY_URL"): os.environ.pop(k, None)

# 1. auth off -> developer, no gateway needed
os.environ["BITFORGE_AUTH"] = "off"
st = FakeSt(); gate = load(st, good_get)
u = gate.require_login(); check("auth off returns local developer", u["dev"] and u["role"] == "Developer")
os.environ.pop("BITFORGE_AUTH")

# 2. no GATEWAY_URL -> locked (fails closed)
st = FakeSt(); gate = load(st, good_get)
check("missing GATEWAY_URL stays locked", blocked(gate, st) and "GATEWAY_URL" in " ".join(st.out))

os.environ["GATEWAY_URL"] = GW + "/"

# 3. no token, no session -> sign-in prompt pointing at the gateway
st = FakeSt(); gate = load(st, good_get)
check("no token -> blocked with gateway link", blocked(gate, st) and st.links == [("Open BitForge sign-in", GW + "/")])

# 4. valid token -> user, token removed from URL, session kept for the next rerun
calls.clear(); st = FakeSt({"t": "abc"}); gate = load(st, good_get)
u = gate.require_login()
check("valid token returns the user", u["name"] == "Asha K" and u["role"] == "Visitor" and u["category"] == "Student")
check("token sent as Bearer to /api/me", calls == [(GW + "/api/me", {"Authorization": "Bearer abc"})])
check("token cleared from URL", getattr(st.query_params, "cleared", False))
check("next rerun without token still signed in", gate.require_login()["name"] == "Asha K")

# 5. expired token (401)
st = FakeSt({"t": "old"}); gate = load(st, lambda *a, **k: Resp(401, {"ok": False}))
check("401 -> blocked, message shown, token cleared", blocked(gate, st) and "expired" in " ".join(st.out) and st.query_params.cleared)

# 6. gateway unreachable
def boom(*a, **k): raise sys.modules["requests"].RequestException("down")
st = FakeSt({"t": "x"}); gate = load(st, boom)
check("unreachable gateway -> blocked with message", blocked(gate, st) and "could not be reached" in " ".join(st.out))

# 7. server error / non-JSON body
st = FakeSt({"t": "x"}); gate = load(st, lambda *a, **k: Resp(500, None))
check("HTTP 500 -> blocked", blocked(gate, st) and "HTTP 500" in " ".join(st.out))

# 8. session lifetime
st = FakeSt(state={"bf_user": {"name": "n", "role": "Visitor", "verified_at": time.time() - 9 * 3600}}); gate = load(st, good_get)
check("session older than 8 h is rejected", blocked(gate, st))
st = FakeSt(state={"bf_user": {"name": "n", "role": "Visitor", "verified_at": time.time() - 3600}}); gate = load(st, good_get)
check("session younger than 8 h is accepted", gate.require_login()["name"] == "n")

# 9. sign out
st = FakeSt({"t": "abc"}); gate = load(st, good_get); gate.require_login(); gate._sign_out()
check("after sign out -> blocked, link clears gateway session", blocked(gate, st) and st.links[-1] == ("Sign in again", GW + "/?signout=1"))

# 10. a stale token cannot replace a valid session with an error
st = FakeSt({"t": "bad"}, {"bf_user": {"name": "keep", "role": "Visitor", "verified_at": time.time()}})
gate = load(st, lambda *a, **k: Resp(401, {"ok": False}))
check("bad token does not drop an existing valid session", gate.require_login()["name"] == "keep")

sys.exit(0 if all(results) else 1)
