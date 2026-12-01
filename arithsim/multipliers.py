"""Multipliers = partial-product generation + column reduction + final adder.
arch string: "<reducer>+<final adder>", e.g. "dadda+kogge_stone"."""
from .netlist import Netlist
from .adders import build_adder
from . import compressors as cmp_


def _put(cols, k, sig):
    if sig != "0" and k < len(cols):
        cols[k].append(sig)


# ---------- partial products ----------
def pp_unsigned(nl, A, B):
    n = len(A); cols = [[] for _ in range(2 * n)]
    for i in range(n):
        for j in range(n):
            cols[i + j].append(nl.gate("AND2", A[j], B[i]))
    return cols


def pp_baugh_wooley(nl, A, B):
    n = len(A); cols = [[] for _ in range(2 * n)]
    for i in range(n):
        for j in range(n):
            one_sign = (i == n - 1) != (j == n - 1)
            cols[i + j].append(nl.gate("NAND2" if one_sign else "AND2", A[j], B[i]))
    cols[n].append("1"); cols[2 * n - 1].append("1")
    return cols


def pp_booth4(nl, A, B):
    """Radix-4 Booth, signed n-bit (n even), with sign-extension elimination."""
    n = len(A); assert n % 2 == 0, "Booth radix-4 needs an even width"
    cols = [[] for _ in range(2 * n)]
    for i in range(n // 2):
        b0 = B[2 * i - 1] if i else "0"; b1 = B[2 * i]; b2 = B[2 * i + 1]
        n0, n1, n2 = (nl.gate("INV", x) for x in (b0, b1, b2))
        one = nl.gate("XOR2", b1, b0)
        two = nl.gate("OR2", nl.gate("AND2", b2, nl.gate("AND2", n1, n0)),
                             nl.gate("AND2", n2, nl.gate("AND2", b1, b0)))
        neg = b2
        for j in range(n + 1):
            aj = A[j] if j < n else A[n - 1]
            ajm = A[j - 1] if j else "0"
            pp = nl.gate("XOR2", nl.gate("OR2", nl.gate("AND2", one, aj),
                                                nl.gate("AND2", two, ajm)), neg)
            _put(cols, 2 * i + j, nl.gate("INV", pp) if j == n else pp)
        _put(cols, 2 * i, neg)
    K = (-sum(1 << (n + 2 * i) for i in range(n // 2))) % (1 << (2 * n))
    for k in range(2 * n):
        if (K >> k) & 1:
            cols[k].append("1")
    return cols


# ---------- column reduction (each returns columns of height <= 2) ----------
def reduce_wallace(nl, cols):
    """Classic greedy Wallace: every group of 3 bits goes through an FA and every leftover
    pair through an HA, stage after stage, until each column has at most 2 bits.
    (Fewest stages, but uses more HAs than Dadda.)"""
    W = len(cols)
    while max(len(c) for c in cols) > 2:
        new = [[] for _ in range(W)]
        for k in range(W):
            b = list(cols[k])
            while len(b) >= 3:
                s, c = nl.fa(b.pop(0), b.pop(0), b.pop(0))
                _put(new, k, s); _put(new, k + 1, c)
            if len(b) == 2:
                s, c = nl.ha(*b); b = []
                _put(new, k, s); _put(new, k + 1, c)
            for x in b:
                _put(new, k, x)
        cols = new
    return cols


def reduce_dadda(nl, cols):
    W = len(cols); h = max(len(c) for c in cols)
    seq = [2]
    while seq[-1] < h:
        seq.append(seq[-1] * 3 // 2)
    for d in [x for x in seq if x < h][::-1]:
        new = [[] for _ in range(W)]; carries = [[] for _ in range(W + 1)]
        for k in range(W):
            bits, inc, sums = list(cols[k]), carries[k], []
            height = len(bits) + len(inc)
            while height > d:
                if height - d >= 2 and len(bits) >= 3:
                    s, c = nl.fa(bits.pop(0), bits.pop(0), bits.pop(0)); height -= 2
                elif len(bits) >= 2:
                    s, c = nl.ha(bits.pop(0), bits.pop(0)); height -= 1
                else:
                    break
                sums.append(s)
                if c != "0": carries[k + 1].append(c)
            for x in bits + [s for s in sums if s != "0"] + inc:
                _put(new, k, x)
        cols = new
    return cols if max(len(c) for c in cols) <= 2 else reduce_wallace(nl, cols)


def reduce_c42(nl, cols, approx_cols=0, kind="a"):
    """4:2-compressor reduction. Columns below approx_cols use approximate compressors."""
    W = len(cols)
    for _ in range(64):
        if max(len(c) for c in cols) <= 2:
            break
        new = [[] for _ in range(W)]; pend = [[] for _ in range(W + 1)]
        for k in range(W):
            bits, couts, ci = list(cols[k]), pend[k], 0
            while len(bits) >= 4:
                x, bits = bits[:4], bits[4:]
                if k < approx_cols:
                    s, c = cmp_.approx42(nl, *x, kind=kind)
                else:
                    cin = couts[ci] if ci < len(couts) else "0"; ci += 1
                    s, c, co = cmp_.comp42_opt(nl, *x, cin)
                    pend[k + 1].append(co)
                _put(new, k, s); _put(new, k + 1, c)
            for x in couts[ci:]:
                _put(new, k, x)
            while len(bits) >= 3:
                s, c = nl.fa(bits.pop(0), bits.pop(0), bits.pop(0))
                _put(new, k, s); _put(new, k + 1, c)
            for x in bits:
                _put(new, k, x)
        cols = new
    return cols if max(len(c) for c in cols) <= 2 else reduce_wallace(nl, cols)


def reduce_array(nl, A, B):
    """Classic carry-save array: one row of FA/HA per multiplier bit."""
    n = len(A)
    S = {j: nl.gate("AND2", A[j], B[0]) for j in range(n)}; C = {}
    for i in range(1, n):
        nS = {k: v for k, v in S.items() if k < i}; nC = {}
        for k in range(i, i + n):
            bits = [x for x in (S.get(k), nl.gate("AND2", A[k - i], B[i]), C.get(k)) if x and x != "0"]
            if len(bits) == 3:   s, c = nl.fa(*bits)
            elif len(bits) == 2: s, c = nl.ha(*bits)
            else:                s, c = (bits[0] if bits else "0"), "0"
            nS[k] = s; nC[k + 1] = c
        S, C = nS, nC
    cols = [[] for _ in range(2 * n)]
    for k in range(2 * n):
        for d in (S, C):
            if k in d and d[k] != "0": cols[k].append(d[k])
    return cols


def final_add(nl, cols, final):
    A = [c[0] if len(c) > 0 else "0" for c in cols]
    B = [c[1] if len(c) > 1 else "0" for c in cols]
    return build_adder(nl, final, A, B, "0")[0]


UNSIGNED = ("array", "wallace", "dadda", "c42", "c42x_a", "c42x_b")
SIGNED = ("booth_wallace", "booth_dadda", "bw_wallace", "bw_dadda")


def make(arch, n, signed=False):
    red, _, fin = arch.partition("+"); fin = fin or "rca"
    nl = Netlist(f"mul{'s' if signed else 'u'}_{arch}_{n}", "mul_s" if signed else "mul_u", n)
    A, B = nl.input_bus("a", n), nl.input_bus("b", n)
    if signed:
        pp = pp_booth4 if red.startswith("booth") else pp_baugh_wooley
        cols = pp(nl, A, B)
        cols = (reduce_wallace if red.endswith("wallace") else reduce_dadda)(nl, cols)
        sg = lambda x: x - (((x >> (n - 1)) & 1) << n)
        nl.golden = lambda v: (sg(v["a"]) * sg(v["b"])) % (1 << (2 * n))
    else:
        if red == "array":
            cols, fin = reduce_array(nl, A, B), "rca"
        else:
            cols = pp_unsigned(nl, A, B)
            if red == "wallace": cols = reduce_wallace(nl, cols)
            elif red == "dadda": cols = reduce_dadda(nl, cols)
            elif red == "c42":   cols = reduce_c42(nl, cols)
            elif red in ("c42x_a", "c42x_b"):
                cols = reduce_c42(nl, cols, approx_cols=n, kind=red[-1])
                nl.approx, nl.max_val = True, (2 ** n - 1) ** 2
            else:
                raise ValueError(arch)
        nl.golden = lambda v: v["a"] * v["b"]
    nl.outputs = final_add(nl, cols, fin)
    return nl
