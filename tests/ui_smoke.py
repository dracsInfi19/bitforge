"""Runs app.py end-to-end against stand-ins for streamlit/altair (neither needed installed).
Checks the app's logic/data flow, NOT its visual rendering."""
import os, runpy, sys, types, traceback
sys.path.insert(0, os.getcwd())
os.environ["BITFORGE_AUTH"] = "off"   # app.py calls gate.require_login(); skip the gateway check in this test

class Any:
    def __call__(self, *a, **k): return Any()
    def __getattr__(self, n): return Any()
    def __add__(self, o): return Any()
    def __eq__(self, o): return Any()
    def __lt__(self, o): return Any()
    __hash__ = object.__hash__

def make_altair():
    m = types.ModuleType("altair"); a = Any()
    for n in ("Chart","X","Y","Color","Size","Stroke","Scale","Tooltip","Text","condition","value"):
        setattr(m, n, a)
    m.datum = Any(); return m

class S:
    """Stand-in for streamlit; also used for sidebar/columns/tabs/containers."""
    def __init__(self, over, buttons):
        self.over, self.buttons, self.session_state, self.calls = over, buttons, {}, 0
        self.sidebar = self; self.md = []; self.errors = []; self.stopped = False
        self.column_config = types.SimpleNamespace(**{k: (lambda *a, **kw: {}) for k in
                             ("NumberColumn","TextColumn","ProgressColumn","CheckboxColumn")})
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cache_data(self, **kw): return lambda f: f
    def selectbox(self, label, options, index=0, **kw):
        return self.over.get(label, list(options)[index])
    def segmented_control(self, label, options, default=None, **kw):
        return self.over.get(label, self.session_state.get(kw.get('key'), default))
    def text_area(self, label, key=None, **kw): return self.session_state.get(key, '')
    def text_input(self, label, key=None, **kw): return self.over.get(label, self.session_state.get(key, ''))
    def select_slider(self, label, options, value=None, **kw): return self.over.get(label, value)
    def checkbox(self, label, value=False, **kw): return self.over.get(label, value)
    def multiselect(self, label, options, default=None, **kw):
        return self.over.get(label, default if default is not None else [])
    def radio(self, label, options, index=0, **kw): return self.over.get(label, list(options)[index])
    def slider(self, label, lo, hi, value=None, **kw): return self.over.get(label, value)
    def file_uploader(self, *a, **k): return None
    def button(self, label, **kw): return self.buttons.get(label, False)
    def chat_input(self, *a, **k): return self.over.get("chat_input")
    def columns(self, n, **kw): return [self] * (n if isinstance(n, int) else len(n))
    def tabs(self, names): return [self] * len(names)
    def container(self, **k): return self
    def expander(self, *a, **k): return self
    def spinner(self, *a, **k): return self
    def stop(self): self.stopped = True; raise SystemExit
    def markdown(self, text='', **k): self.md.append(str(text)); return self
    def error(self, text='', **k): self.errors.append(str(text)); return self
    def __getattr__(self, name):          # markdown, caption, dataframe, metric, altair_chart, ...
        return lambda *a, **k: self

def run(label, over=None, buttons=None, state=None, expect=None, over2=None):
    over = {**(over or {}), **(over2 or {})}
    page = {"custom": "workspace", "library": "library"}.get(over.get("Workspace"), "explorer")
    state = {"page": page, **(state or {})}
    st = S(over, buttons or {"▶ Run comparison": True, "Run width sweep": True})
    st.session_state.update(state)
    for m in [k for k in sys.modules if k in ("gate", "theme", "ui") or k.startswith("ui.")]:
        sys.modules.pop(m)       # modules bind the streamlit stand-in at import time; reload them for each run
    sys.modules["streamlit"] = st; sys.modules["altair"] = make_altair()
    try:
        runpy.run_path("app.py", run_name="__main__")
    except SystemExit:
        pass
    except Exception:
        print(f"FAIL  {label}"); traceback.print_exc(); return False
    import re
    win = next((m for m in st.md if 'class="winner"' in m), None)
    name = re.search(r'class="name"[^>]*>(?:🏆 )?([^<]+)<', win).group(1) if win else None
    reached_end = any("Keep in mind" in m for m in st.md) or any("Critical path" in m for m in st.md)
    if expect:
        errs, shown = st.errors, " ".join(st.md)
        if expect == "error_shown": print("ok   ", label, "-> error shown:", (errs or ["(none)"])[0][:80]) if errs else print("FAIL ", label, "no error shown"); return bool(errs)
        if expect == "not_correct": print("ok   ", label, "-> flagged as not correct") if any("Not correct" in m for m in st.md + errs) else print("FAIL ", label); return any("Not correct" in m for m in st.md + errs)
    mine = over.get('Workspace') == 'custom'
    nowin = over.get('Workspace') == 'library'
    if st.errors or (st.stopped and not mine) or (not win and not nowin) or not reached_end:
        print(f"FAIL  {label}: winner={name} end={reached_end} stopped={st.stopped} errors={st.errors}"); return False
    print(f"ok    {label}: winner = {name}")
    return True

def custom_ex(i):
    from arithsim import custom
    return list(custom.EXAMPLES.values())[i]

def ks8():
    from arithsim import custom, designs
    return custom.export_verilog(designs.build("add", "kogge_stone", 8), "ks8")

def page_run(label, page, state=None, buttons=None, over=None, expect=None, check=None):
    """Render a page that has no winner card; fail on any exception or error message."""
    st = S(over or {}, buttons or {})
    st.session_state.update({"page": page, **(state or {})})
    for m in [k for k in sys.modules if k in ("gate", "theme", "ui") or k.startswith("ui.")]:
        sys.modules.pop(m)
    sys.modules["streamlit"] = st; sys.modules["altair"] = make_altair()
    try:
        runpy.run_path("app.py", run_name="__main__")
    except SystemExit:
        pass
    except Exception:
        print(f"FAIL  {label}"); traceback.print_exc(); return False
    if st.errors:
        print(f"FAIL  {label}: {st.errors}"); return False
    if expect and not any(expect in m for m in st.md):
        print(f"FAIL  {label}: expected text not shown: {expect!r}"); return False
    if check and not check(st.session_state):
        print(f"FAIL  {label}: state check failed"); return False
    print(f"ok    {label}"); return True


def saved(name, text, mode="add", family="add", n=8):
    return {name: dict(text=text, mode=mode, expr=None, optimize=False, family=family, n=n)}


if __name__ == "__main__":
    ok = all([
        run("adders 16 (defaults)"),
        run("adders, fastest + own weights", {"Priority": "high_speed", "Use my own weights instead of the priority above": True}),
        run("subtractors 8, smallest", {"Circuit": "sub", "Width": 8, "Priority": "low_area"}),
        run("adders 64, lowest power", {"Width": 64, "Priority": "low_power"}),
        run("unsigned mult 8 + approx", {"Circuit": "mul_u", "Width": 8, "Include approximate designs": True,
            "Architectures": ["array","wallace+rca","dadda+kogge_stone","c42x_a+rca","c42x_b+kogge_stone"]}),
        run("signed mult 8", {"Circuit": "mul_s", "Width": 8, "Priority": "min_pdp",
            "Architectures": ["booth_wallace+rca","bw_dadda+kogge_stone","booth_dadda+brent_kung"]}),
        run("compressors", {"Circuit": "cmp", "Include approximate designs": True,
            "Architectures": ["fa_3_2","c42_std","c42_opt","counter_7_3","approx42_a","approx42_b"]}),
        run("no button, auto-run only", buttons={}),
        run("MINE: default example", {"Workspace": "custom"}),
        run("MINE: carry-lookahead example", {"Workspace": "custom"}, state={"mine_mode": custom_ex(1)[0], "mine_text": custom_ex(1)[1]}),
        run("MINE: multiplier example", {"Workspace": "custom"}, state={"mine_mode": custom_ex(2)[0], "mine_text": custom_ex(2)[1]}),
        run("MINE: buggy design", {"Workspace": "custom"}, state={"mine_text": custom_ex(1)[1].replace("assign s[2] = p[2] ^ c2;", "assign s[2] = p[2] ^ c1;"), "mine_mode": "add"}, expect="not_correct"),
        run("MINE: syntax error", {"Workspace": "custom"}, state={"mine_text": "module m(a,s); input a; output s; assign s = a +;"}, expect="error_shown"),
        run("CUSTOM: save to library", {"Workspace": "custom", "Design name": "ks8"}, buttons={"Save to library": True},
            state={"mine_mode": "add", "mine_text": ks8()}),
        run("LIBRARY: compare saved + built-in", {"Workspace": "library", "Saved designs to compare": ["ks8"],
            "Add built-in architectures": ["rca", "kogge_stone"]}, state={"mine_mode": "add", "mine_text": ks8(), "lib": saved("ks8", ks8())}),
        run("EXPLORER: includes saved design", {"Width": 8}, state={"lib": saved("ks8", ks8())}),
        run("EXPLORER: saved design of another width is ignored", {"Width": 16}, state={"lib": saved("ks8", ks8())}),
        page_run("PAGE: overview", "home", state={"activity": [{"Time": "10:00:00", "Action": "Explorer comparison", "Result": "Kogge-Stone", "Detail": "16-bit"}]}),
        page_run("PAGE: overview with saved design", "home", state={"lib": saved("ks8", ks8())}),
        page_run("PAGE: library (empty)", "library"),
        page_run("PAGE: learn", "learn"),
        page_run("PAGE: settings", "settings"),
        page_run("PAGE: account", "account", state={"bf_user": {"name": "Asha K", "role": "Visitor", "email": "a@b.co", "category": "Student", "id": "visitor:1"}}),
        page_run("PAGE: system + self-test", "system", buttons={"Run engine self-test": True}),
        page_run("PAGE: info panel hidden", "home", state={"panel_open": False}),
        page_run("PAGE: assistant (empty)", "assistant"),
        page_run("PAGE: assistant answers a typed question", "assistant", over={"chat_input": "What is PDP?"},
                 check=lambda s: len(s["chat"]) == 2 and s["chat"][1]["role"] == "assistant" and "energy" in s["chat"][1]["content"].lower()),
        page_run("PAGE: assistant explains the explorer page from a seed", "assistant",
                 state={"assistant_seed": "Explain what I am looking at on the Architecture explorer page.", "explain_page": "explorer",
                        "ctx_store": {"explorer": "Circuit: 16-bit Adders.\n1. Kogge-Stone: delay 120 ps"}},
                 check=lambda s: "Kogge-Stone" in s["chat"][1]["content"] and s["chat"][1]["engine"] == "Built-in knowledge base"),
        page_run("PAGE: assistant with earlier conversation", "assistant", state={"chat": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello", "engine": "Built-in knowledge base"}]}),
        page_run("PAGE: feedback", "feedback", state={"fb_sent": [{"Time": "10:00:00", "Page": "home", "Rating": "\u2605\u2605\u2605", "Topic": "General", "Comment": "ok", "Status": "sent"}]}),
        page_run("PAGE: feedback shows a confirmation", "feedback", state={"fb_flash": ("saved", "Thank you. Your feedback was sent.", __import__("time").time())}),
        page_run("EXPLORER: context stored for the assistant", "explorer", check=lambda s: "Top designs" in s.get("ctx_store", {}).get("explorer", "")),
        page_run("CUSTOM: context stored for the assistant", "workspace", check=lambda s: "Verification" in s.get("ctx_store", {}).get("workspace", "")),
        run("MINE: formula mode", {"Workspace": "custom"}, state={"mine_mode": "expr", "mine_text": "module c(x1,x2,x3,sum,carry);input x1,x2,x3;output sum,carry;wire t;assign t=x1^x2;assign sum=t^x3;assign carry=(x1&x2)|(t&x3);endmodule"}, over2={"Formula that must hold for every input": "sum + 2*carry == x1 + x2 + x3"}),
    ])
    sys.exit(0 if ok else 1)
