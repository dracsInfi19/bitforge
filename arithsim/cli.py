import argparse, sys
from . import designs, liberty
from .rank import PRESETS, SHORT, LABEL, LEAD, rank, conclusion
from .metrics import verify


def parse_weights(s):
    w = {}
    for part in s.split(","):
        k, v = part.split("="); w[SHORT[k.strip()]] = float(v)
    return w


def table(ranked, approx):
    cols = ["#", "architecture", "delay_ps", "area_um2", "power_uW", "pdp_fJ", "adp", "gates", "depth", "score", "P"]
    if approx: cols[-1:-1] = ["nmed", "mred"]
    lines = []
    def fmt(r, c):
        if c == "#": return str(r["rank"])
        if c == "architecture": return r["arch"]
        if c == "P": return "*" if r["pareto"] else ""
        v = r[c]
        return f"{v:.3f}" if c in ("score", "nmed", "mred") else (f"{v:.0f}" if c in ("gates", "depth", "adp") else f"{v:.2f}")
    data = [[fmt(r, c) for c in cols] for r in ranked]
    wid = [max(len(c), *(len(d[i]) for d in data)) for i, c in enumerate(cols)]
    lines.append("  ".join(c.ljust(w) for c, w in zip(cols, wid)))
    lines.append("  ".join("-" * w for w in wid))
    lines += ["  ".join(x.ljust(w) for x, w in zip(d, wid)) for d in data]
    return "\n".join(lines)


def plot(ranked, path, title):
    from .plotting import make_fig
    make_fig(ranked, title).savefig(path, dpi=150)


def cmd_compare(a):
    if a.lib:
        info = liberty.load(a.lib)
        print(f"library: {info['name']} (Vdd {info['vdd']} V), cells: " + ", ".join(f"{k}={v}" for k, v in info['cells'].items()))
        if info['missing']: print('  (placeholder used for: ' + ', '.join(info['missing']) + ')')
    names = a.archs.split(",") if a.archs else None
    rows = designs.sweep(a.kind, a.n, names, a.vectors, a.approx)
    for r in rows:
        if not r["ok"]:
            print(f"! {r['arch']}: FAILED verification{' - ' + r['error'] if 'error' in r else ''}", file=sys.stderr)
    weights = parse_weights(a.weights) if a.weights else dict(PRESETS[a.preset])
    has_approx = any(r.get("nmed", 0) > 0 for r in rows)
    if has_approx and "nmed" not in weights:
        weights["nmed"] = 0.25
    lead = None if a.weights else LEAD.get(a.preset)
    ranked = rank(rows, weights, a.method, lead)
    approx = has_approx
    print(f"\n{(str(a.n) + '-bit ') if a.n else ''}{designs.KINDS[a.kind]} | preset/weights: {a.weights or a.preset} | {a.method}\n")
    print(table(ranked, approx)); print()
    text = conclusion(ranked, weights, a.method, lead)
    print(text.replace("**", ""))
    if a.plot and ranked: plot(ranked, a.plot, f"{a.n}-bit {a.kind}"); print(f"\nplot -> {a.plot}")
    if a.report:
        with open(a.report, "w") as f:
            f.write(f"# {a.n}-bit {designs.KINDS[a.kind]} comparison\n\n```\n{table(ranked, approx)}\n```\n\n{text}\n")
        print(f"report -> {a.report}")


def cmd_libinfo(a):
    info = liberty.load(a.path, apply=False)
    print(f"{info['name']}  Vdd={info['vdd']}")
    for t, c in info["cells"].items():
        ar, d0, R, cin, cs, lk = info["params"][t]
        print(f"  {t:6} <- {c:14} area {ar:7.3f}  d0 {d0:6.1f} ps  R {R:5.2f} ps/fF  cin {cin:5.2f} fF  leak {lk:7.1f} nW")
    if info["missing"]: print("  not found (placeholder used):", ", ".join(info["missing"]))


def cmd_custom(a):
    from . import custom, service
    if a.lib: print("library:", liberty.load(a.lib)["name"])
    text = open(a.file, errors="ignore").read()
    try:
        r = service.run_custom(text, a.check, a.formula, a.optimize, a.vectors, a.preset, None, not a.no_compare)
    except custom.CustomError as e:
        print("Problem with your design:", e); sys.exit(2)
    v, row = r["verify"], r["row"]
    ports = ", ".join(f"{k}[{n}]" for k, n in r["ports"]["inputs"].items()) + "  ->  " + ", ".join(f"{k}[{n}]" for k, n in r["ports"]["outputs"].items())
    print(f"ports: {ports}   | {row['gates']} live gates" + (f" ({r['unused_gates']} unused gates ignored)" if r["unused_gates"] else ""))
    if not v["checked"]: print("function: not checked")
    elif v["ok"]: print(f"function: OK on all {v['tested']} tested input vectors")
    else: print(f"function: FAILS on {v['bad']} of {v['tested']} vectors, e.g. {v['example']}")
    print(f"delay {row['delay_ps']:.0f} ps | area {row['area_um2']:.1f} um2 | power {row['power_uW']:.2f} uW | PDP {row['pdp_fJ']:.2f} fJ | depth {row['depth']}")
    print("critical path:", row["crit_path"].replace(">", " > "))
    if r["mine"]:
        print(f"\nRank: #{r['mine']['rank']} of {len(r['ranked'])} (vs built-in {r['family']} at {r['n']} bits)\n")
        print(table(r["ranked"], False))
        print("\n" + r["conclusion"].replace("**", ""))


def cmd_list(a):
    for k, d in designs.KINDS.items():
        print(f"{k:6} {d}\n       " + ", ".join(designs.archs(k, approx=True)) + "\n")


def cmd_selftest(a):
    bad = 0
    for kind in designs.KINDS:
        widths = [0] if kind == "cmp" else [int(x) for x in a.widths.split(",")]
        for n in widths:
            for arch in designs.archs(kind, approx=True):
                if kind in ("mul_s",) and n % 2: continue
                nl = designs.build(kind, arch, n)
                if nl.approx: continue
                ok, N, nb = verify(nl, 4000)
                if not ok:
                    bad += 1; print(f"FAIL {kind} {arch} n={n}: {nb}/{N} mismatches")
    print("selftest:", "all designs match the golden model" if not bad else f"{bad} failures")
    sys.exit(1 if bad else 0)


def main():
    p = argparse.ArgumentParser(prog="arithsim", description="Compare arithmetic circuit architectures")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare", help="evaluate and rank architectures")
    c.add_argument("kind", choices=list(designs.KINDS)); c.add_argument("n", type=int, nargs="?", default=0, help="bit width (omit for cmp)")
    c.add_argument("--archs", help="comma list; default = all for that kind")
    c.add_argument("--preset", default="balanced", choices=list(PRESETS))
    c.add_argument("--weights", help="e.g. delay=3,area=1,power=2,pdp=1")
    c.add_argument("--method", default="topsis", choices=["topsis", "weighted"])
    c.add_argument("--vectors", type=int, default=4096, help="random vectors for power")
    c.add_argument("--approx", action="store_true", help="include approximate designs")
    c.add_argument("--lib", help="Liberty (.lib) file for real cell area/delay/power data")
    c.add_argument("--plot"); c.add_argument("--report")
    c.set_defaults(fn=cmd_compare)
    li = sub.add_parser("libinfo", help="show what arithsim extracts from a Liberty file")
    li.add_argument("path"); li.set_defaults(fn=cmd_libinfo)
    cu = sub.add_parser("custom", help="test your own netlist (gate-level Verilog subset)")
    cu.add_argument("file"); cu.add_argument("--check", default="add", choices=list(__import__("arithsim.custom", fromlist=["x"]).MODES))
    cu.add_argument("--formula", help='with --check expr, e.g. "sum + 2*carry == x1 + x2 + x3"')
    cu.add_argument("--preset", default="balanced", choices=list(PRESETS)); cu.add_argument("--vectors", type=int, default=4096)
    cu.add_argument("--optimize", action="store_true", help="merge duplicate / constant logic before measuring")
    cu.add_argument("--no-compare", action="store_true"); cu.add_argument("--lib"); cu.set_defaults(fn=cmd_custom)
    sub.add_parser("list", help="list architectures").set_defaults(fn=cmd_list)
    s = sub.add_parser("selftest", help="verify every design against golden models")
    s.add_argument("--widths", default="2,3,4,5,6,8,16"); s.set_defaults(fn=cmd_selftest)
    a = p.parse_args(); a.fn(a)
