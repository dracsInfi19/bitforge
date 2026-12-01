"""Verification, load-aware static timing, switching-activity power, error metrics."""
import numpy as np
from .netlist import LIB, TECH, WIRE_CAP, simulate


def to_int(bits, weights=None):
    acc = 0
    for i, b in enumerate(bits):
        w = (1 << i) if weights is None else weights[i]
        acc = acc + b.astype(object) * w
    return acc


def make_inputs(nl, N=4096, seed=0, corners=True, exhaustive=True, max_exh=16):
    names = [s for bus in nl.buses.values() for s in bus]
    k = len(names)
    if exhaustive and k <= max_exh:
        idx = np.arange(1 << k, dtype=np.uint32)
        return {s: ((idx >> j) & 1).astype(np.uint8) for j, s in enumerate(names)}, 1 << k
    rng = np.random.default_rng(seed)
    data = {s: rng.integers(0, 2, N, dtype=np.uint8) for s in names}
    if corners and N >= 8:
        for j, s in enumerate(names):
            data[s][0], data[s][1], data[s][2], data[s][3] = 0, 1, j % 2, (j + 1) % 2
        for bi, bus in enumerate(nl.buses.values()):      # long carry chain: a=all ones, b=1
            for j, s in enumerate(bus):
                data[s][4] = 1 if bi == 0 else int(j == 0)
    return data, N


def _run(nl, data, N):
    v = simulate(nl, data, N)
    got = to_int([v[o] for o in nl.outputs], nl.weights)
    ints = {b: to_int([data[s] for s in sigs]) for b, sigs in nl.buses.items()}
    return got, nl.golden(ints)


def verify(nl, N=3000, seed=1):
    """Functional check against the golden model. Returns (ok, vectors tested, mismatches)."""
    data, N = make_inputs(nl, N, seed)
    got, exp = _run(nl, data, N)
    bad = sum(1 for g, e in zip(got, exp) if g != e)
    return bad == 0, N, bad


def error_metrics(nl, N=20000, seed=3):
    """ER, MED, NMED, MRED for approximate designs (uniform random / exhaustive inputs)."""
    data, N = make_inputs(nl, N, seed, corners=False)
    got, exp = _run(nl, data, N)
    g = np.array([int(x) for x in got], float); e = np.array([int(x) for x in exp], float)
    ed = np.abs(g - e); nz = e > 0
    return dict(er=float(np.mean(ed > 0)), med=float(ed.mean()),
                nmed=float(ed.mean() / nl.max_val),
                mred=float(np.mean(ed[nz] / e[nz])) if nz.any() else 0.0)


def analyze(nl, n_vec=4096, vdd=None, freq=100e6, seed=7, out_load=3.0):
    """Area, load-dependent critical-path delay, dynamic+leakage power and derived metrics."""
    vdd = TECH["vdd"] if vdd is None else vdd
    nl = nl.pruned()
    load = {}
    for _, t, ins in nl.gates:
        for s in ins:
            load[s] = load.get(s, 0.0) + LIB[t][3] + WIRE_CAP
    for o in nl.outputs:
        load[o] = load.get(o, 0.0) + out_load

    arr, depth, pred = {}, {}, {}
    area = leak = 0.0; trans = 0
    for out, t, ins in nl.gates:
        a, d0, R, _, cself, lk, tr = LIB[t]
        src = max(ins, key=lambda s: arr.get(s, 0.0))
        arr[out] = arr.get(src, 0.0) + d0 + R * (cself + load.get(out, 0.0))
        depth[out] = depth.get(src, 0) + 1
        pred[out] = (src, t)
        area += a; leak += lk * 1e-9; trans += tr
    worst = max(nl.outputs, key=lambda s: arr.get(s, 0.0))
    delay = arr.get(worst, 0.0)
    path, s = [], worst
    while s in pred:
        s, t = pred[s][0], pred[s][1]; path.append(t)
    path = path[::-1]

    data, N = make_inputs(nl, n_vec, seed, corners=False, exhaustive=False)
    v = simulate(nl, data, N)
    pdyn = 0.0
    for out, t, _ in nl.gates:
        alpha = np.count_nonzero(v[out][1:] != v[out][:-1]) / (N - 1)
        pdyn += 0.5 * alpha * (LIB[t][4] + load.get(out, 0.0)) * 1e-15 * vdd ** 2 * freq
    power = pdyn + leak
    pdp = power * delay * 1e-12 * 1e15           # fJ
    return dict(gates=len(nl.gates), transistors=trans, depth=depth.get(worst, 0),
                area_um2=area, delay_ps=delay, power_uW=power * 1e6,
                dyn_uW=pdyn * 1e6, leak_uW=leak * 1e6,
                pdp_fJ=pdp, edp=pdp * delay, adp=area * delay, padp=area * pdp,
                crit_path=">".join(path))
