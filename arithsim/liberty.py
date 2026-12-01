"""Minimal Liberty (.lib) reader. Finds the smallest cell implementing each gate type
(matched by Boolean function, so cell names don't matter), extracts area, leakage, input
capacitance and fits the NLDM delay tables to  delay = d0 + R * load  at a mid-range slew."""
import itertools, re
import numpy as np
from .netlist import FN, set_library, reset_library

ARITY = {"INV": 1, "AND2": 2, "OR2": 2, "XOR2": 2, "XNOR2": 2, "NAND2": 2, "NOR2": 2, "MUX2": 3}
TIME = {"fs": 1e-3, "ps": 1.0, "ns": 1e3, "us": 1e6}
CAP = {"ff": 1.0, "pf": 1e3, "nf": 1e6}
POW = {"pw": 1e-3, "nw": 1.0, "uw": 1e3, "mw": 1e6, "w": 1e9}


class Node:
    def __init__(self, name, args):
        self.name, self.args, self.attrs, self.kids = name, args, {}, []
    def find(self, name): return [k for k in self.kids if k.name == name]


def _tokenize(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S).replace("\\\n", " ")
    return re.findall(r'"[^"]*"|[{}();:,]|[^\s{}();:,"]+', text)


def parse(text):
    toks, pos = _tokenize(text), 0

    def body(node):
        nonlocal pos
        while pos < len(toks) and toks[pos] != "}":
            name = toks[pos]; pos += 1
            if pos >= len(toks): break
            t = toks[pos]
            if t == ":":
                pos += 1; val = []
                while pos < len(toks) and toks[pos] != ";":
                    val.append(toks[pos]); pos += 1
                pos += 1
                node.attrs[name] = " ".join(val).strip('"')
            elif t == "(":
                pos += 1; args = []
                while pos < len(toks) and toks[pos] != ")":
                    if toks[pos] != ",": args.append(toks[pos].strip('"'))
                    pos += 1
                pos += 1
                if pos < len(toks) and toks[pos] == "{":
                    pos += 1; child = Node(name, args); body(child); pos += 1
                    node.kids.append(child)
                else:
                    if pos < len(toks) and toks[pos] == ";": pos += 1
                    node.attrs[name] = args
    root = Node("root", []); body(root)
    libs = root.find("library")
    if not libs: raise ValueError("no library() group found - is this a Liberty file?")
    return libs[0]


def _unit(s, table, default):
    m = re.match(r"\s*([0-9.]+)\s*([a-zA-Z]+)", s or "")
    return float(m.group(1)) * table.get(m.group(2).lower(), default) if m else default


def _nums(s):
    return [float(x) for x in re.split(r"[,\s]+", s.strip()) if x]


def _bool_fn(expr):
    toks = re.findall(r"[A-Za-z_][A-Za-z0-9_\[\]]*|[!'&*|+^()]", expr); pos = 0
    def peek(): return toks[pos] if pos < len(toks) else None
    def atom():
        nonlocal pos
        t = toks[pos]; pos += 1
        if t == "!": s = f"({atom()}^1)"
        elif t == "(":
            s = or_(); pos += 1
        else: s = f"v['{t}']"
        while peek() == "'": pos += 1; s = f"({s}^1)"
        return s
    def and_():
        nonlocal pos
        l = atom()
        while True:
            if peek() in ("&", "*"): pos += 1; l = f"({l}&{atom()})"
            elif peek() is not None and (peek() in ("(", "!") or re.match(r"[A-Za-z_]", peek())):
                l = f"({l}&{atom()})"
            else: return l
    def xor_():
        nonlocal pos
        l = and_()
        while peek() == "^": pos += 1; l = f"({l}^{and_()})"
        return l
    def or_():
        nonlocal pos
        l = xor_()
        while peek() in ("|", "+"): pos += 1; l = f"({l}|{xor_()})"
        return l
    return eval("lambda v: " + or_())


def _match_type(func, pins):
    k = len(pins)
    try: f = _bool_fn(func)
    except Exception: return None
    for t, n in ARITY.items():
        if n != k: continue
        want = tuple(FN[t](*[(m >> j) & 1 for j in range(k)]) for m in range(1 << k))
        for perm in itertools.permutations(pins):
            try:
                got = tuple(f({perm[j]: (m >> j) & 1 for j in range(k)}) & 1 for m in range(1 << k))
            except Exception: break
            if got == want: return t
    return None


def _fit(table, templates, tf, cf):
    tmpl = templates.get(table.args[0] if table.args else "", {})
    a1 = table.attrs.get("index_1") or tmpl.get("index_1"); a2 = table.attrs.get("index_2") or tmpl.get("index_2")
    vals = table.attrs.get("values")
    if not (a1 and a2 and vals): return None
    i1, i2 = _nums(a1[0]), _nums(a2[0]); M = np.array([_nums(r) for r in vals])
    if M.shape != (len(i1), len(i2)): return None
    if "capacitance" in str(tmpl.get("variable_1", "")): load, M = np.array(i1), M.T
    else: load = np.array(i2)
    row = M[M.shape[0] // 2] * tf; load = load * cf; n = min(5, len(load))
    if n < 2: return None
    R, d0 = np.polyfit(load[:n], row[:n], 1)
    return max(d0, 1.0), max(R, 0.1)


def load_text(text, apply=True):
    lib = parse(text)
    tf = _unit(lib.attrs.get("time_unit"), TIME, 1e3)
    cu = lib.attrs.get("capacitive_load_unit", ["1", "pf"])
    cf = float(cu[0]) * CAP.get(str(cu[1]).lower(), 1e3) if len(cu) > 1 else 1e3
    lu = lib.attrs.get("leakage_power_unit"); pf = _unit(lu, POW, 1.0) if lu else 1.0
    templates = {k.args[0]: {**k.attrs} for k in lib.find("lu_table_template") if k.args}
    best = {}
    for cell in lib.find("cell"):
        if any(k.name in ("ff", "latch", "statetable") for k in cell.kids): continue
        pins = cell.find("pin")
        ins = [p for p in pins if p.attrs.get("direction") == "input"]
        outs = [p for p in pins if p.attrs.get("direction") == "output" and "function" in p.attrs]
        if len(outs) != 1 or not ins: continue
        t = _match_type(outs[0].attrs["function"], [p.args[0] for p in ins])
        if not t: continue
        try: area = float(cell.attrs["area"])
        except (KeyError, ValueError): continue
        fits = [f for tm in outs[0].find("timing") for tb in tm.kids
                if tb.name in ("cell_rise", "cell_fall") for f in [_fit(tb, templates, tf, cf)] if f]
        if not fits: continue
        d0, R = np.mean([f[0] for f in fits]), np.mean([f[1] for f in fits])
        cin = np.mean([float(p.attrs.get("capacitance", 0)) for p in ins]) * cf
        try: leak = float(cell.attrs["cell_leakage_power"]) * pf
        except (KeyError, ValueError):
            lk = [float(g.attrs["value"]) for g in cell.find("leakage_power") if "value" in g.attrs]
            leak = float(np.mean(lk)) * pf if lk else 0.0
        entry = (area, float(d0), float(R), float(cin), 0.5 * float(cin), float(leak), cell.args[0])
        if t not in best or entry[0] < best[t][0]: best[t] = entry
    vdd = float(lib.attrs["nom_voltage"]) if "nom_voltage" in lib.attrs else None
    name = lib.args[0] if lib.args else "liberty"
    info = dict(name=name, vdd=vdd, cells={t: b[6] for t, b in best.items()},
                missing=[t for t in ARITY if t not in best],
                params={t: b[:6] for t, b in best.items()})
    if apply:
        if not best: raise ValueError("no usable combinational cells found in this library")
        set_library({t: b[:6] for t, b in best.items()}, vdd, name)
    return info


def load(path, apply=True):
    with open(path, errors="ignore") as f:
        return load_text(f.read(), apply)
