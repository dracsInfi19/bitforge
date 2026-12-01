"""Gate-level netlist core: cell library, netlist builder with constant folding and
structural hashing, dead-logic pruning, and bit-parallel simulation."""
import copy
import numpy as np

# cell: (area um2, intrinsic delay ps, drive ps/fF, input cap fF, self cap fF, leakage nW, transistors)
# PLACEHOLDER numbers in the spirit of a 45 nm library. Replace with real Liberty data later.
LIB = {
    "INV":   (0.53,  6, 4.0, 1.5, 0.8,  5,  2),
    "NAND2": (0.80,  9, 5.0, 1.6, 1.0,  8,  4),
    "NOR2":  (0.80, 11, 6.0, 1.7, 1.0,  8,  4),
    "AND2":  (1.06, 18, 4.0, 1.0, 1.2, 10,  6),
    "OR2":   (1.06, 20, 4.0, 1.0, 1.2, 10,  6),
    "XOR2":  (1.60, 26, 6.0, 3.0, 1.5, 18, 10),
    "XNOR2": (1.60, 26, 6.0, 3.0, 1.5, 18, 10),
    "MUX2":  (1.86, 28, 5.0, 2.5, 1.5, 22, 12),
}
WIRE_CAP = 0.3  # fF added per fanout pin

_PLACEHOLDER = dict(LIB)
TECH = {"name": "placeholder (illustrative 45 nm-like)", "vdd": 1.0}


def set_library(cells, vdd=None, name="custom"):
    """Swap cell data in place. cells: {type: (area, d0_ps, R_ps_per_fF, cin_fF, cself_fF, leak_nW)}.
    Types missing from `cells` keep their placeholder values. Transistor counts stay as-is."""
    new = {}
    for t, ph in _PLACEHOLDER.items():
        new[t] = (*cells[t], ph[6]) if t in cells else ph
    LIB.clear(); LIB.update(new)
    TECH["name"] = name
    if vdd: TECH["vdd"] = vdd


def reset_library():
    LIB.clear(); LIB.update(_PLACEHOLDER)
    TECH["name"], TECH["vdd"] = "placeholder (illustrative 45 nm-like)", 1.0

FN = {
    "INV":   lambda a: a ^ 1,
    "AND2":  lambda a, b: a & b,
    "OR2":   lambda a, b: a | b,
    "XOR2":  lambda a, b: a ^ b,
    "XNOR2": lambda a, b: (a ^ b) ^ 1,
    "NAND2": lambda a, b: (a & b) ^ 1,
    "NOR2":  lambda a, b: (a | b) ^ 1,
    "MUX2":  lambda s, d0, d1: (d1 & s) | (d0 & (s ^ 1)),   # s=0 -> d0, s=1 -> d1
}
COMMUTATIVE = {"AND2", "OR2", "XOR2", "XNOR2", "NAND2", "NOR2"}
CONST = ("0", "1")


class Netlist:
    def __init__(self, name="", kind="", n=0, optimize=True):
        self.name, self.kind, self.n = name, kind, n
        self.optimize = optimize   # False = keep gates exactly as given (no folding / sharing)
        self.gates = []        # (out, type, ins) in topological order
        self.buses = {}        # bus name -> [signals], LSB first
        self.outputs = []      # output signals, LSB first
        self.weights = None    # output bit weights (default 2**i)
        self.golden = None     # f({bus: object-int array}) -> expected value array
        self.approx = False
        self.max_val = None
        self._cache, self._inv = {}, {}

    # ---------- construction ----------
    def input_bus(self, name, n):
        sigs = [f"{name}{i}" for i in range(n)]
        self.buses[name] = sigs
        return sigs

    def gate(self, t, *i):
        if not self.optimize:
            out = f"n{len(self.gates)}"
            self.gates.append((out, t, tuple(i)))
            return out
        any_const = any(x in CONST for x in i)
        if t == "INV":
            a, = i
            if a in CONST:
                return "1" if a == "0" else "0"
            if a in self._inv:
                return self._inv[a]
        elif t == "AND2":
            a, b = i
            if "0" in i: return "0"
            if a == "1": return b
            if b == "1": return a
            if a == b: return a
        elif t == "OR2":
            a, b = i
            if "1" in i: return "1"
            if a == "0": return b
            if b == "0": return a
            if a == b: return a
        elif t == "XOR2":
            a, b = i
            if a == b: return "0"
            if a == "0": return b
            if b == "0": return a
            if a == "1": return self.gate("INV", b)
            if b == "1": return self.gate("INV", a)
        elif t == "XNOR2" and (any_const or i[0] == i[1]):
            return self.gate("INV", self.gate("XOR2", *i))
        elif t == "NAND2" and (any_const or i[0] == i[1]):
            return self.gate("INV", self.gate("AND2", *i))
        elif t == "NOR2" and (any_const or i[0] == i[1]):
            return self.gate("INV", self.gate("OR2", *i))
        elif t == "MUX2":
            s, d0, d1 = i
            if s == "0": return d0
            if s == "1": return d1
            if d0 == d1: return d0
            if d0 == "0" and d1 == "1": return s
            if d0 == "1" and d1 == "0": return self.gate("INV", s)
            if d0 == "0": return self.gate("AND2", s, d1)
            if d1 == "0": return self.gate("AND2", self.gate("INV", s), d0)
            if d1 == "1": return self.gate("OR2", s, d0)
            if d0 == "1": return self.gate("OR2", self.gate("INV", s), d1)
        key = (t, tuple(sorted(i)) if t in COMMUTATIVE else tuple(i))
        if key in self._cache:
            return self._cache[key]
        out = f"n{len(self.gates)}"
        self.gates.append((out, t, tuple(i)))
        self._cache[key] = out
        if t == "INV":
            self._inv[out] = i[0]
        return out

    # composite cells built from the primitives above
    def ha(self, a, b):
        return self.gate("XOR2", a, b), self.gate("AND2", a, b)

    def fa(self, a, b, c):
        x = self.gate("XOR2", a, b)
        s = self.gate("XOR2", x, c)
        co = self.gate("OR2", self.gate("AND2", a, b), self.gate("AND2", x, c))
        return s, co

    def tree(self, t, sigs, empty):
        sigs = list(sigs)
        if not sigs:
            return empty
        while len(sigs) > 1:
            nxt = [self.gate(t, sigs[k], sigs[k + 1]) for k in range(0, len(sigs) - 1, 2)]
            if len(sigs) % 2:
                nxt.append(sigs[-1])
            sigs = nxt
        return sigs[0]

    def and_tree(self, sigs): return self.tree("AND2", sigs, "1")
    def or_tree(self, sigs):  return self.tree("OR2", sigs, "0")

    # ---------- utilities ----------
    def pruned(self):
        live = set(self.outputs)
        for out, t, ins in reversed(self.gates):
            if out in live:
                live.update(ins)
        nl = copy.copy(self)
        nl.gates = [g for g in self.gates if g[0] in live]
        return nl


def simulate(nl, inputs, N):
    """Bit-parallel zero-delay simulation. inputs: {signal: uint8 array of length N}."""
    v = {"0": np.zeros(N, np.uint8), "1": np.ones(N, np.uint8)}
    v.update(inputs)
    for out, t, ins in nl.gates:
        v[out] = FN[t](*[v[x] for x in ins])
    return v
