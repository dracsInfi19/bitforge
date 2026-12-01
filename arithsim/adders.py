"""Adder architectures. Every builder takes (nl, A, B, cin) with LSB-first signal lists
and returns (sum_bits, carry_out), so they plug into subtractors and multipliers."""
import math


def _pg(nl, A, B):
    return ([nl.gate("XOR2", a, b) for a, b in zip(A, B)],
            [nl.gate("AND2", a, b) for a, b in zip(A, B)])


def _blk(n):
    return max(4, round(math.sqrt(n)))


def ripple(nl, A, B, cin):
    c, sums, carries = cin, [], []
    for a, b in zip(A, B):
        carries.append(c)                 # carries[t] = carry into bit t
        s, c = nl.fa(a, b, c)
        sums.append(s)
    return sums, c, carries


def rca(nl, A, B, cin):
    s, c, _ = ripple(nl, A, B, cin)
    return s, c


def cla(nl, A, B, cin, blk=4):
    """Block carry-lookahead: flat lookahead inside blocks, ripple between blocks."""
    n = len(A); p, g = _pg(nl, A, B)
    c, sums = cin, []
    for s0 in range(0, n, blk):
        idx = list(range(s0, min(s0 + blk, n)))
        carries = [c]
        for t in range(len(idx)):
            terms = [nl.and_tree([g[idx[u]]] + [p[idx[v]] for v in range(u + 1, t + 1)])
                     for u in range(t + 1)]
            terms.append(nl.and_tree([p[idx[v]] for v in range(t + 1)] + [c]))
            carries.append(nl.or_tree(terms))
        sums += [nl.gate("XOR2", p[i], carries[t]) for t, i in enumerate(idx)]
        c = carries[-1]
    return sums, c


def cskip(nl, A, B, cin, blk=None):
    """Carry-skip. NOTE: plain STA counts the false ripple path through each block,
    so its reported delay is pessimistic (known limitation of static timing)."""
    n = len(A); blk = blk or _blk(n); p, _ = _pg(nl, A, B)
    c, sums = cin, []
    for s0 in range(0, n, blk):
        sl = slice(s0, min(s0 + blk, n))
        s, cout, _ = ripple(nl, A[sl], B[sl], c)
        sums += s
        c = nl.gate("MUX2", nl.and_tree(p[sl]), cout, c)
    return sums, c


def cselect(nl, A, B, cin, blk=None):
    n = len(A); blk = blk or _blk(n)
    c, sums = cin, []
    for s0 in range(0, n, blk):
        sl = slice(s0, min(s0 + blk, n))
        if s0 == 0:
            s, c, _ = ripple(nl, A[sl], B[sl], c)
            sums += s
        else:
            s0_, c0, _ = ripple(nl, A[sl], B[sl], "0")
            s1_, c1, _ = ripple(nl, A[sl], B[sl], "1")
            sums += [nl.gate("MUX2", c, x, y) for x, y in zip(s0_, s1_)]
            c = nl.gate("MUX2", c, c0, c1)
    return sums, c


def cinc(nl, A, B, cin, blk=None):
    """Carry-increment: blocks add with cin=0, then are 'incremented' by the block carry."""
    n = len(A); blk = blk or _blk(n); p, _ = _pg(nl, A, B)
    c, sums = cin, []
    for s0 in range(0, n, blk):
        sl = slice(s0, min(s0 + blk, n)); pb = p[sl]
        _, cout0, car0 = ripple(nl, A[sl], B[sl], "0")
        for t in range(len(pb)):
            ct = nl.gate("OR2", car0[t], nl.gate("AND2", nl.and_tree(pb[:t]), c))
            sums.append(nl.gate("XOR2", pb[t], ct))
        c = nl.gate("OR2", cout0, nl.gate("AND2", nl.and_tree(pb), c))
    return sums, c


# ---- parallel-prefix adders: a network is a generator of levels, each a list of (i, j)
# meaning group_i = group_i o group_j ----
def _ks(n):
    d = 1
    while d < n:
        yield [(i, i - d) for i in range(d, n)]; d *= 2

def _sk(n):
    l = 0
    while (1 << l) < n:
        yield [(i, ((i >> l) << l) - 1) for i in range(n) if (i >> l) & 1]; l += 1

def _bk(n):
    d = 1
    while d < n:
        yield [(i, i - d) for i in range(2 * d - 1, n, 2 * d)]; d *= 2
    d //= 2
    while d >= 1:
        yield [(i, i - d) for i in range(3 * d - 1, n, 2 * d)]; d //= 2

def _hc(n):
    yield [(i, i - 1) for i in range(1, n, 2)]
    d = 2
    while d < n:
        yield [(i, i - d) for i in range(1, n, 2) if i - d >= 1]; d *= 2
    yield [(i, i - 1) for i in range(2, n, 2)]

def _lf(n):
    yield [(i, i - 1) for i in range(1, n, 2)]
    m, l = n // 2, 0
    while (1 << l) < m:
        yield [(2 * k + 1, 2 * (((k >> l) << l) - 1) + 1) for k in range(m) if (k >> l) & 1]; l += 1
    yield [(i, i - 1) for i in range(2, n, 2)]


def prefix_adder(nl, A, B, cin, network):
    n = len(A); p, g = _pg(nl, A, B)
    G, P = list(g), list(p)
    G[0] = nl.gate("OR2", g[0], nl.gate("AND2", p[0], cin))      # fold carry-in into bit 0
    for level in network(n):
        Gs, Ps = G[:], P[:]
        for i, j in level:
            G[i] = nl.gate("OR2", Gs[i], nl.gate("AND2", Ps[i], Gs[j]))
            P[i] = nl.gate("AND2", Ps[i], Ps[j])
    sums = [nl.gate("XOR2", p[0], cin)] + [nl.gate("XOR2", p[i], G[i - 1]) for i in range(1, n)]
    return sums, G[n - 1]


ARCHS = {
    "rca": rca, "cla": cla, "cskip": cskip, "cselect": cselect, "cinc": cinc,
    "kogge_stone":    lambda nl, A, B, c: prefix_adder(nl, A, B, c, _ks),
    "brent_kung":     lambda nl, A, B, c: prefix_adder(nl, A, B, c, _bk),
    "sklansky":       lambda nl, A, B, c: prefix_adder(nl, A, B, c, _sk),
    "han_carlson":    lambda nl, A, B, c: prefix_adder(nl, A, B, c, _hc),
    "ladner_fischer": lambda nl, A, B, c: prefix_adder(nl, A, B, c, _lf),
}


def build_adder(nl, arch, A, B, cin="0"):
    return ARCHS[arch](nl, A, B, cin)


def make(arch, n, sub=False):
    from .netlist import Netlist
    nl = Netlist(f"{'sub' if sub else 'add'}_{arch}_{n}", "sub" if sub else "add", n)
    A, B = nl.input_bus("a", n), nl.input_bus("b", n)
    if sub:                                   # a - b = a + ~b + 1 ; cout = 1 means no borrow
        B, cin = [nl.gate("INV", b) for b in B], "1"
        nl.golden = lambda v: v["a"] - v["b"] + (1 << n)
    else:
        cin = nl.input_bus("cin", 1)[0]
        nl.golden = lambda v: v["a"] + v["b"] + v["cin"]
    s, co = build_adder(nl, arch, A, B, cin)
    nl.outputs = s + [co]
    return nl
