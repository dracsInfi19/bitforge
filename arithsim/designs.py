"""Registry of architectures per kind, and the sweep that evaluates them."""
from . import adders, multipliers, compressors
from .metrics import analyze, verify, error_metrics

FINALS = ["rca", "kogge_stone", "brent_kung", "sklansky"]
KINDS = {"add": "adders", "sub": "subtractors (a-b)", "mul_u": "unsigned multipliers",
         "mul_s": "signed multipliers", "cmp": "compressors / counters"}


def archs(kind, approx=False):
    if kind in ("add", "sub"):
        return list(adders.ARCHS)
    if kind == "mul_u":
        out = ["array"] + [f"{r}+{f}" for r in ("wallace", "dadda", "c42") for f in FINALS]
        if approx:
            out += [f"{r}+{f}" for r in ("c42x_a", "c42x_b") for f in ("rca", "kogge_stone")]
        return out
    if kind == "mul_s":
        return [f"{r}+{f}" for r in multipliers.SIGNED for f in FINALS]
    if kind == "cmp":
        return [a for a in compressors.ARCHS if approx or "approx" not in a]
    raise ValueError(f"unknown kind {kind!r}; choose from {list(KINDS)}")


def build(kind, arch, n):
    if kind in ("add", "sub"):
        return adders.make(arch, n, sub=(kind == "sub"))
    if kind in ("mul_u", "mul_s"):
        return multipliers.make(arch, n, signed=(kind == "mul_s"))
    if kind == "cmp":
        return compressors.make(arch)
    raise ValueError(kind)


def evaluate(kind, arch, n, n_vec=4096):
    row = dict(kind=kind, arch=arch, n=n, ok=False, er=0.0, med=0.0, nmed=0.0, mred=0.0)
    try:
        nl = build(kind, arch, n)
        if nl.approx:
            row["ok"] = True
            row.update(error_metrics(nl))
        else:
            row["ok"] = verify(nl)[0]
        row.update(analyze(nl, n_vec))
    except Exception as e:                       # keep sweeping; flag the failure
        row["error"] = f"{type(e).__name__}: {e}"
    return row


def sweep(kind, n, arch_list=None, n_vec=4096, approx=False):
    return [evaluate(kind, a, n, n_vec) for a in (arch_list or archs(kind, approx))]