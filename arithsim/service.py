"""Thin orchestration layer shared by the CLI and the Streamlit app."""
from collections import Counter

from . import custom, designs, liberty
from .metrics import analyze
from .netlist import reset_library, TECH
from .rank import LEAD, PRESETS, SHORT, rank, conclusion


def use_library(lib_text=None):
    """Apply a Liberty library (text) or fall back to the placeholder cells. Returns info dict."""
    if lib_text:
        return liberty.load_text(lib_text)
    reset_library()
    return dict(name=TECH["name"], vdd=TECH["vdd"], cells={}, missing=[], params={})


def make_weights(preset="balanced", custom=None, has_approx=False):
    w = {SHORT.get(k, k): float(v) for k, v in custom.items() if float(v) > 0} if custom else dict(PRESETS[preset])
    if has_approx and "nmed" not in w:
        w["nmed"] = 0.25
    return w


def run(kind, n, archs=None, vectors=4096, approx=False, preset="balanced", custom=None,
        method="topsis", lib_text=None):
    info = use_library(lib_text)
    rows = designs.sweep(kind, n, archs, vectors, approx)
    weights = make_weights(preset, custom, any(r.get("nmed", 0) > 0 for r in rows))
    lead = None if custom else LEAD.get(preset)
    ranked = rank(rows, weights, method, lead)
    return dict(rows=rows, ranked=ranked, weights=weights, method=method, lib=info, lead=lead,
                failed=[r for r in rows if not r["ok"]],
                conclusion=conclusion(ranked, weights, method, lead))


def scaling(kind, archs, widths, vectors=2048, lib_text=None):
    """Evaluate the same architectures at several widths (to see how rankings change)."""
    use_library(lib_text)
    out = []
    for n in widths:
        out += [r for r in designs.sweep(kind, n, archs, vectors) if r["ok"]]
    return out


def gate_mix(kind, arch, n):
    """Gate-type counts of the pruned netlist (what actually gets built)."""
    nl = designs.build(kind, arch, n).pruned()
    return dict(Counter(t for _, t, _ in nl.gates))


def _pct(a, b):
    return (a / b - 1) * 100 if b else 0.0


def _phrase(p, lower, higher):
    return None if abs(p) < 1 else f"{abs(p):.0f}% {lower if p < 0 else higher}"


def explain(ranked):
    """Short plain-English lines: how the winner compares with each single-metric leader."""
    from .info import pretty
    if not ranked:
        return []
    best, groups = ranked[0], {}
    for key, label in (("delay_ps", "fastest"), ("area_um2", "smallest"), ("power_uW", "lowest-power")):
        groups.setdefault(min(ranked, key=lambda r: r[key])["arch"], []).append(label)
    out = []
    for arch, labels in groups.items():
        lab = " and ".join(labels)
        if arch == best["arch"]:
            out.append(f"It is also the **{lab}** design.")
            continue
        lead = next(r for r in ranked if r["arch"] == arch)
        bits = [_phrase(_pct(best["delay_ps"], lead["delay_ps"]), "faster", "slower"),
                _phrase(_pct(best["area_um2"], lead["area_um2"]), "smaller", "larger"),
                _phrase(_pct(best["power_uW"], lead["power_uW"]), "less power", "more power")]
        out.append(f"Compared with the {lab} ({pretty(arch)}): " + ", ".join(b for b in bits if b) + ".")
    return out


def run_custom(text, mode="add", expr=None, optimize=False, vectors=4096, preset="balanced",
               lib_text=None, compare=True):
    """Parse + check + measure a user-supplied netlist and rank it against the built-in family.
    Raises custom.CustomError with a readable message for bad input."""
    info = use_library(lib_text)
    nl = custom.parse(text, optimize)
    custom.configure(nl, mode, expr)
    ver = custom.verify_custom(nl)
    n = custom.width(nl)
    row = dict(kind="custom", arch="your_design", n=n, ok=ver["ok"], er=0.0, med=0.0, nmed=0.0, mred=0.0)
    row.update(analyze(nl, vectors))
    live = row["gates"]
    rows = [row]
    fam = custom.FAMILY.get(mode)
    if compare and fam and ver["ok"]:
        rows += designs.sweep(fam, n, None, vectors)
    weights = make_weights(preset, None, False)
    lead = LEAD.get(preset)
    ranked = rank(rows, weights, "topsis", lead)
    mine = next((r for r in ranked if r["arch"] == "your_design"), None) if len(ranked) > 1 else None
    return dict(row=row, mine=mine, ranked=ranked, verify=ver, n=n, family=fam, lib=info, lead=lead,
                total_gates=len(nl.gates), live_gates=live, unused_gates=len(nl.gates) - live,
                ports=dict(inputs={k: len(v) for k, v in nl.buses.items()},
                           outputs={k: len(v) for k, v in nl.out_ports.items()}),
                conclusion=conclusion(ranked, weights, "topsis", lead) if ranked else "")


def explain_vs(mine, ranked):
    """Plain-English comparison of a custom design against the built-in single-metric leaders."""
    from .info import pretty
    others = [r for r in ranked if r["arch"] != "your_design"]
    if not others:
        return []
    groups = {}
    for key, label in (("delay_ps", "fastest"), ("area_um2", "smallest"), ("power_uW", "lowest-power")):
        groups.setdefault(min(others, key=lambda r: r[key])["arch"], []).append(label)
    out = []
    for arch, labels in groups.items():
        lead = next(r for r in others if r["arch"] == arch)
        bits = [_phrase(_pct(mine["delay_ps"], lead["delay_ps"]), "faster", "slower"),
                _phrase(_pct(mine["area_um2"], lead["area_um2"]), "smaller", "larger"),
                _phrase(_pct(mine["power_uW"], lead["power_uW"]), "less power", "more power")]
        txt = ", ".join(b for b in bits if b) or "about the same on speed, size and power"
        out.append(f"Versus the built-in {' and '.join(labels)} ({pretty(arch)}): {txt}.")
    return out
