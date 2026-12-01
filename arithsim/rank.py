"""Pareto front, TOPSIS / weighted-sum ranking, and a written conclusion."""
import numpy as np

SHORT = {"delay": "delay_ps", "area": "area_um2", "power": "power_uW", "pdp": "pdp_fJ",
         "adp": "adp", "edp": "edp", "padp": "padp", "nmed": "nmed", "er": "er", "mred": "mred"}
LABEL = {"delay_ps": "delay (ps)", "area_um2": "area (um2)", "power_uW": "power (uW)",
         "pdp_fJ": "PDP (fJ)", "adp": "ADP", "edp": "EDP", "padp": "PADP", "nmed": "NMED",
         "er": "error rate", "mred": "MRED"}
PRESETS = {
    "balanced":   dict(delay_ps=.25, area_um2=.25, power_uW=.25, pdp_fJ=.25),
    "high_speed": dict(delay_ps=.88, area_um2=.04, power_uW=.04, pdp_fJ=.04),
    "low_power":  dict(delay_ps=.04, area_um2=.04, power_uW=.88, pdp_fJ=.04),
    "low_area":   dict(delay_ps=.04, area_um2=.88, power_uW=.04, pdp_fJ=.04),
    "min_pdp":    dict(delay_ps=.10, area_um2=.05, power_uW=.10, pdp_fJ=.75),
}


# single-goal presets rank directly by that metric ("Fastest" really is the fastest)
LEAD = {"high_speed": "delay_ps", "low_power": "power_uW", "low_area": "area_um2", "min_pdp": "pdp_fJ"}


def _mat(rows, keys):
    return np.array([[r[k] for k in keys] for r in rows], float)


def pareto_mask(rows, keys=("delay_ps", "area_um2", "power_uW")):
    X = _mat(rows, keys); m = len(X); mask = np.ones(m, bool)
    for i in range(m):
        for j in range(m):
            if i != j and np.all(X[j] <= X[i]) and np.any(X[j] < X[i]):
                mask[i] = False; break
    return mask


def topsis(rows, weights):
    keys = list(weights); w = np.array([weights[k] for k in keys], float); w /= w.sum()
    X = _mat(rows, keys); nrm = np.linalg.norm(X, axis=0); nrm[nrm == 0] = 1
    V = X / nrm * w
    db = np.linalg.norm(V - V.min(0), axis=1); dw = np.linalg.norm(V - V.max(0), axis=1)
    return dw / (db + dw + 1e-12)


def weighted_sum(rows, weights):
    keys = list(weights); w = np.array([weights[k] for k in keys], float); w /= w.sum()
    X = _mat(rows, keys); lo, hi = X.min(0), X.max(0)
    N = (X - lo) / np.where(hi - lo == 0, 1, hi - lo)
    return 1 - N @ w


def rank(rows, weights, method="topsis", lead=None):
    """Rank rows that passed verification. Adds score / rank / pareto. Returns sorted copy.
    With lead=<metric>, designs are ordered by that metric (ties broken by the weighted score)
    and score becomes 1 - min-max(metric), so the bars match the order."""
    good = [dict(r) for r in rows if r.get("ok") and "delay_ps" in r]
    if not good:
        return []
    sc = (topsis if method == "topsis" else weighted_sum)(good, weights)
    pm = pareto_mask(good)
    for r, s, p in zip(good, sc, pm):
        r["score"], r["pareto"], r["_tie"] = float(s), bool(p), float(s)
    if lead:
        lo, hi = min(r[lead] for r in good), max(r[lead] for r in good)
        for r in good:
            r["score"] = 1.0 if hi == lo else 1 - (r[lead] - lo) / (hi - lo)
        good.sort(key=lambda r: (r[lead], -r["_tie"]))
    else:
        good.sort(key=lambda r: -r["score"])
    for i, r in enumerate(good, 1):
        r["rank"] = i; r.pop("_tie", None)
    return good


def conclusion(ranked, weights, method, lead=None):
    if not ranked:
        return "No design passed functional verification."
    best = ranked[0]; k = ranked[0]["kind"]; n = ranked[0]["n"]
    wtxt = ", ".join(f"{LABEL[m].split(' (')[0]} {v / sum(weights.values()):.0%}" for m, v in weights.items())
    how = f"ranked by {LABEL[lead]}" if lead else f"{method.upper()}, weights: {wtxt}"
    out = [f"Best overall ({how}) for {str(n) + '-bit ' if n else ''}{k}: **{best['arch']}** "
           f"- delay {best['delay_ps']:.0f} ps, area {best['area_um2']:.1f} um2, "
           f"power {best['power_uW']:.1f} uW, PDP {best['pdp_fJ']:.2f} fJ."]
    leaders = {}
    for m in ("delay_ps", "area_um2", "power_uW", "pdp_fJ"):
        leaders[m] = min(ranked, key=lambda r: r[m])
    out.append("Per-metric leaders: " + "; ".join(
        f"{LABEL[m].split(' (')[0]} -> {r['arch']}" for m, r in leaders.items()) + ".")
    tr = []
    for m, r in leaders.items():
        if r["arch"] != best["arch"] and m != "pdp_fJ":
            d = (best[m] / r[m] - 1) * 100
            tr.append(f"{d:+.0f}% {LABEL[m].split(' (')[0]} vs the {LABEL[m].split(' (')[0]} leader ({r['arch']})")
    if tr:
        out.append("Trade-offs of the winner: " + "; ".join(tr) + ".")
    par = [r["arch"] for r in ranked if r["pareto"]]
    out.append(f"Pareto-optimal (delay/area/power): {', '.join(par)}. "
               "Designs not on this list are beaten on all three at once and can be dropped.")
    if any(r["nmed"] > 0 for r in ranked):
        out.append("Approximate designs trade accuracy for savings; check NMED/MRED before choosing one.")
    return "\n\n".join(out)
