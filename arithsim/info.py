"""Plain-English descriptions shown in the UI."""

METRICS = {
    "Delay (ps)": "Time for the slowest path from any input to any output (critical path). Lower is faster.",
    "Area (um2)": "Sum of the areas of all cells. Lower is cheaper.",
    "Power (uW)": "Switching power (from random-input activity) plus leakage. Lower is better.",
    "PDP (fJ)": "Power x delay: energy per operation. Lower is more energy-efficient.",
    "EDP": "Energy x delay (PDP x delay). Penalises slow designs more than PDP does.",
    "ADP": "Area x delay. Good single number for 'small and fast'.",
    "PADP": "Power x area x delay. Combined cost across all three.",
    "Gates / transistors": "Gate count and an estimated transistor count of the netlist.",
    "Depth": "Number of gates on the critical path.",
    "ER / NMED / MRED": "Approximate designs only: error rate, normalised mean error distance, mean relative error distance.",
    "Score": "TOPSIS (or weighted-sum) closeness to the ideal design, 0 to 1, using your priority weights.",
    "Pareto": "Not beaten by any other design on delay, area and power at the same time.",
}

_ADD = {
    "rca": "Ripple-carry: a chain of full adders. Smallest and lowest power, but delay grows linearly with width.",
    "cla": "Carry-lookahead (4-bit blocks): computes carries in parallel inside each block, ripples between blocks.",
    "cskip": "Carry-skip: ripple blocks with a bypass when a whole block propagates. (Static timing shows it pessimistically.)",
    "cselect": "Carry-select: each block computed for carry-in 0 and 1, then a mux picks. Fast but duplicates logic.",
    "cinc": "Carry-increment: blocks add with carry-in 0, then are incremented by the block carry. Cheaper than carry-select.",
    "kogge_stone": "Parallel-prefix with minimum depth and low fanout, but the most cells and wiring. Usually the fastest.",
    "brent_kung": "Parallel-prefix with the fewest cells (about 2 log n depth). Small and low power, moderately fast.",
    "sklansky": "Parallel-prefix with minimum depth and few cells, but high fanout on some nodes.",
    "han_carlson": "Kogge-Stone on odd bits plus one extra stage: about half the cells for one extra level of delay.",
    "ladner_fischer": "Sklansky variant that trades one level of depth for lower fanout.",
}
_RED = {
    "array": "Array multiplier: rows of carry-save adders, then a ripple adder. Simple, regular, slow.",
    "wallace": "Wallace tree: reduces partial products in the fewest stages using full and half adders.",
    "dadda": "Dadda tree: same stage count as Wallace but delays reduction, so it uses fewer adders.",
    "c42": "Reduces partial products with exact 4:2 compressors (fewer stages, regular layout).",
    "c42x_a": "APPROXIMATE 4:2 compressors (type A) in the low half of the product: smaller, with some error.",
    "c42x_b": "APPROXIMATE 4:2 compressors (type B) in the low half of the product: more accurate than A.",
    "booth_wallace": "Signed radix-4 Booth encoding (half the partial products) + Wallace tree.",
    "booth_dadda": "Signed radix-4 Booth encoding (half the partial products) + Dadda tree.",
    "bw_wallace": "Signed Baugh-Wooley partial products + Wallace tree.",
    "bw_dadda": "Signed Baugh-Wooley partial products + Dadda tree.",
}
_CMP = {
    "fa_3_2": "3:2 compressor = full adder.",
    "c42_std": "Exact 4:2 compressor built from two full adders.",
    "c42_opt": "Exact 4:2 compressor using XOR/MUX; the carry-out does not depend on carry-in.",
    "counter_5_3": "5:3 counter: counts five input bits into a 3-bit result.",
    "counter_7_3": "7:3 counter: counts seven input bits into a 3-bit result.",
    "approx42_a": "Approximate 4:2 (no carry in/out). Smallest, errors on several input patterns.",
    "approx42_b": "Approximate 4:2 (no carry in/out). Only wrong when all four inputs are 1.",
}


def describe(kind, arch):
    if arch == "your_design":
        return "Your own architecture, built exactly from the netlist you provided."
    if arch.startswith("custom:"):
        return "Saved custom design, measured from the netlist entered in the Custom design workspace."
    if kind in ("add", "sub"):
        d = _ADD.get(arch, "")
        return d + (" Subtractor: computes a - b as a + ~b + 1." if kind == "sub" else "")
    if kind == "cmp":
        return _CMP.get(arch, "")
    red, _, fin = arch.partition("+")
    out = _RED.get(red, "")
    if fin and red != "array":
        out += f" Final adder: {fin.replace('_', '-')} ({_ADD.get(fin, '').split(':')[0] or fin})."
    return out


def arch_table(kind, archs):
    return [{"Architecture": a, "What it is": describe(kind, a)} for a in archs]


# ---------- friendly names ----------
_PRETTY = {
    "rca": "Ripple-carry", "cla": "Carry-lookahead", "cskip": "Carry-skip", "cselect": "Carry-select",
    "cinc": "Carry-increment", "kogge_stone": "Kogge-Stone", "brent_kung": "Brent-Kung",
    "sklansky": "Sklansky", "han_carlson": "Han-Carlson", "ladner_fischer": "Ladner-Fischer",
    "array": "Array", "wallace": "Wallace", "dadda": "Dadda", "c42": "4:2 compressor",
    "c42x_a": "Approx 4:2 (A)", "c42x_b": "Approx 4:2 (B)", "booth_wallace": "Booth + Wallace",
    "booth_dadda": "Booth + Dadda", "bw_wallace": "Baugh-Wooley + Wallace", "bw_dadda": "Baugh-Wooley + Dadda",
    "fa_3_2": "3:2 (full adder)", "c42_std": "4:2 (two full adders)", "c42_opt": "4:2 (XOR/MUX)",
    "counter_5_3": "5:3 counter", "counter_7_3": "7:3 counter",
    "approx42_a": "Approx 4:2 (A)", "approx42_b": "Approx 4:2 (B)",
}


def pretty(arch):
    if arch == "your_design":
        return "★ Your design"
    if arch.startswith("custom:"):
        return "★ " + arch[len("custom:"):]
    red, _, fin = arch.partition("+")
    name = _PRETTY.get(red, red)
    return f"{name} + {_PRETTY.get(fin, fin)}" if fin and red != "array" else name


def fmt_time(ps):   return f"{ps:.0f} ps" if ps < 1000 else f"{ps / 1000:.2f} ns"
def fmt_area(a):    return f"{a:.0f} µm²" if a >= 10 else f"{a:.1f} µm²"
def fmt_power(p):   return f"{p:.1f} µW" if p < 1000 else f"{p / 1000:.2f} mW"
def fmt_energy(e):  return f"{e:.1f} fJ" if e < 1000 else f"{e / 1000:.2f} pJ"
