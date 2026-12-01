"""Compressors / counters (exact and approximate) as standalone netlists and as cells."""
from .netlist import Netlist


def comp42_std(nl, x1, x2, x3, x4, cin):
    s1, cout = nl.fa(x1, x2, x3)
    s, carry = nl.fa(s1, x4, cin)
    return s, carry, cout


def comp42_opt(nl, x1, x2, x3, x4, cin):
    """XOR/MUX 4:2 compressor; cout does not depend on cin (no long horizontal ripple)."""
    x = nl.gate("XOR2", x1, x2); y = nl.gate("XOR2", x3, x4)
    t = nl.gate("XOR2", x, y)
    cout = nl.gate("MUX2", x, x1, x3)
    s = nl.gate("XOR2", t, cin)
    carry = nl.gate("MUX2", t, x4, cin)
    return s, carry, cout


def approx42(nl, x1, x2, x3, x4, kind="a"):
    """Approximate 4:2 (no cin/cout): value = sum + 2*carry approximates popcount(x)."""
    a, b = nl.gate("AND2", x1, x2), nl.gate("AND2", x3, x4)
    p, q = nl.gate("XOR2", x1, x2), nl.gate("XOR2", x3, x4)
    if kind == "a":        # errors for popcount 2 (split pairs) and 4
        return nl.gate("OR2", p, q), nl.gate("OR2", a, b)
    s = nl.gate("XOR2", p, q)                      # kind "b": only popcount 4 is wrong
    return s, nl.gate("OR2", nl.gate("OR2", a, b), nl.gate("AND2", p, q))


def _pop(v, k):
    acc = 0
    for i in range(k):
        acc = acc + ((v >> i) & 1)
    return acc


ARCHS = ["fa_3_2", "c42_std", "c42_opt", "counter_5_3", "counter_7_3", "approx42_a", "approx42_b"]


def make(arch):
    nl = Netlist(arch, "cmp", 0)
    cin = False
    if arch == "fa_3_2":
        X = nl.input_bus("x", 3); s, c = nl.fa(*X); outs, w, k = [s, c], [1, 2], 3
    elif arch in ("c42_std", "c42_opt"):
        X = nl.input_bus("x", 4); ci = nl.input_bus("cin", 1)[0]; cin = True
        f = comp42_std if arch == "c42_std" else comp42_opt
        s, c, co = f(nl, *X, ci); outs, w, k = [s, c, co], [1, 2, 2], 4
    elif arch == "counter_5_3":
        X = nl.input_bus("x", 5)
        s1, c1 = nl.fa(*X[:3]); s, c2 = nl.fa(s1, X[3], X[4]); m, hi = nl.ha(c1, c2)
        outs, w, k = [s, m, hi], [1, 2, 4], 5
    elif arch == "counter_7_3":
        X = nl.input_bus("x", 7)
        s1, c1 = nl.fa(*X[:3]); s2, c2 = nl.fa(*X[3:6]); s, c3 = nl.fa(s1, s2, X[6])
        m, hi = nl.fa(c1, c2, c3)
        outs, w, k = [s, m, hi], [1, 2, 4], 7
    elif arch.startswith("approx42_"):
        X = nl.input_bus("x", 4); s, c = approx42(nl, *X, kind=arch[-1])
        outs, w, k = [s, c], [1, 2], 4
        nl.approx, nl.max_val = True, 4
    else:
        raise ValueError(arch)
    nl.outputs, nl.weights = outs, w
    nl.golden = (lambda v: _pop(v["x"], k) + v["cin"]) if cin else (lambda v: _pop(v["x"], k))
    return nl