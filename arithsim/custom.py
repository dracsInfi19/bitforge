"""Bring-your-own architecture: a gate-level Verilog subset -> Netlist, with function checking.

Supported:  module/endmodule, input/output/wire (scalars and [H:L] vectors), 
  assign out = expr;      expr uses  ~  &  |  ^  ~^  ?:  ( )  constants 1'b0 1'b1
  and/or/xor/nand/nor/xnor/not/buf  [name] (out, in1, in2, ...);
  fa  (sum, cout, a, b, cin);   ha (sum, carry, a, b);   mux2 (out, sel, d0, d1);
  comp42 (sum, carry, cout, x1, x2, x3, x4, cin);
Every operand is one bit: write a[0], not a."""
import ast
import re
import numpy as np
from .netlist import Netlist, simulate
from .metrics import make_inputs, to_int
from . import compressors


class CustomError(Exception):
    pass


ID = r"[A-Za-z_][A-Za-z0-9_$]*"
GATES = {"and": "AND2", "or": "OR2", "xor": "XOR2", "nand": "NAND2", "nor": "NOR2", "xnor": "XNOR2"}


def _strip(text):
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def _statements(text):
    out, last = [], 0
    for m in re.finditer(r"([^;]*);", text):
        s = m.group(1)
        if s.strip():
            off = m.start(1) + len(s) - len(s.lstrip())
            out.append((" ".join(s.split()), text.count("\n", 0, off) + 1))
        last = m.end()
    if text[last:].strip():
        raise CustomError(f"Line {text.count(chr(10), 0, last) + 1}: missing ';' after: {text[last:].strip()[:60]}")
    return out


def _bits(name, rng):
    if rng is None:
        return [name]
    hi, lo = rng
    if lo > hi: hi, lo = lo, hi
    return [f"{name}[{i}]" for i in range(lo, hi + 1)]


# ---------------- expression parser ----------------
_TOK = re.compile(rf"\s*(~\^|\^~|[~!&|^?:()]|\d+'[bBhHdD][0-9a-fA-F]+|\d+|{ID}(?:\[\d+\])?)")


def _tokens(s, line):
    pos, out = 0, []
    s = s.strip()
    while pos < len(s):
        m = _TOK.match(s, pos)
        if not m:
            hint = (" Arithmetic operators (+ - *) are not supported: draw the circuit as gates, or use fa/ha blocks."
                    if s[pos] in "+-*/%<>=" else "")
            raise CustomError(f"Line {line}: cannot read expression near '{s[pos:pos + 20]}'.{hint}")
        out.append(m.group(1)); pos = m.end()
        while pos < len(s) and s[pos].isspace(): pos += 1
    return out


def _const(tok):
    m = re.fullmatch(r"(?:\d+'[bBhHdD])?([0-9a-fA-F]+)", tok)
    if not m: return None
    v = int(m.group(1), 16 if "'h" in tok.lower() else 10 if "'d" in tok.lower() else 2 if "'" in tok else 10)
    if v not in (0, 1): raise CustomError(f"Constant {tok} is not a single bit (only 0 or 1 allowed)")
    return str(v)


def _parse_expr(s, line, vec):
    toks, pos = _tokens(s, line), 0
    def peek(): return toks[pos] if pos < len(toks) else None
    def eat():
        nonlocal pos; pos += 1; return toks[pos - 1]
    def primary():
        t = peek()
        if t is None: raise CustomError(f"Line {line}: expression ends too early")
        eat()
        if t in ("~", "!"): return ("not", primary())
        if t == "(":
            e = ternary()
            if peek() != ")": raise CustomError(f"Line {line}: missing ')'")
            eat(); return e
        c = _const(t) if re.match(r"\d", t) else None
        if c is not None: return ("const", c)
        if not re.fullmatch(rf"{ID}(\[\d+\])?", t): raise CustomError(f"Line {line}: unexpected '{t}'")
        if "[" not in t and t in vec:
            raise CustomError(f"Line {line}: '{t}' is a multi-bit bus; use a single bit such as {t}[0]")
        return ("sig", t)
    def band():
        l = primary()
        while peek() == "&": eat(); l = ("bin", "&", l, primary())
        return l
    def bxor():
        l = band()
        while peek() in ("^", "~^", "^~"):
            op = eat(); l = ("bin", "^" if op == "^" else "~^", l, band())
        return l
    def bor():
        l = bxor()
        while peek() == "|": eat(); l = ("bin", "|", l, bxor())
        return l
    def ternary():
        c = bor()
        if peek() == "?":
            eat(); a = ternary()
            if peek() != ":": raise CustomError(f"Line {line}: '?' needs a ':'")
            eat(); return ("mux", c, a, ternary())
        return c
    e = ternary()
    if pos != len(toks): raise CustomError(f"Line {line}: unexpected '{toks[pos]}' (operators: ~ & | ^ ~^ ?:)")
    return e


def _ref(tok, line, vec):
    tok = tok.strip()
    c = _const(tok) if re.match(r"\d", tok) else None
    if c is not None: return c
    if not re.fullmatch(rf"{ID}(\[\d+\])?", tok): raise CustomError(f"Line {line}: bad signal '{tok}'")
    if "[" not in tok and tok in vec: raise CustomError(f"Line {line}: '{tok}' is a bus; use a single bit like {tok}[0]")
    return tok


# ---------------- module parser / builder ----------------
def parse(text, optimize=False, name="your_design"):
    text = re.sub(r"\bendmodule\b", " ", _strip(text))
    ins, outs, vec, defs, macros, header = {}, {}, {}, {}, [], []
    declared = set()

    def declare(direction, rng, names, line):
        for n in names:
            n = n.strip()
            if not re.fullmatch(ID, n): raise CustomError(f"Line {line}: bad name '{n}' in declaration")
            if n in declared: raise CustomError(f"Line {line}: '{n}' is declared twice")
            declared.add(n)
            b = _bits(n, rng)
            if rng is not None: vec[n] = b
            if direction == "input": ins[n] = b
            elif direction == "output": outs[n] = b

    for stmt, line in _statements(text):
        m = re.match(rf"module\s+{ID}\s*(?:\((.*)\))?$", stmt)
        if m:
            cur_dir = cur_rng = None
            for item in [x.strip() for x in (m.group(1) or "").split(",") if x.strip()]:
                mm = re.match(rf"(?:(input|output)\s+)?(?:(?:wire|reg)\s+)?(?:\[\s*(\d+)\s*:\s*(\d+)\s*\]\s*)?({ID})$", item)
                if not mm: raise CustomError(f"Line {line}: cannot read port '{item}'")
                d, hi, lo, nm = mm.groups()
                if d: cur_dir, cur_rng = d, ((int(hi), int(lo)) if hi else None)
                header.append(nm)
                if cur_dir: declare(cur_dir, (int(hi), int(lo)) if hi else (cur_rng if not d else None), [nm], line)
            continue
        m = re.match(r"(input|output|wire|reg)\b\s*(?:(?:wire|reg)\s+)?(?:\[\s*(\d+)\s*:\s*(\d+)\s*\]\s*)?(.*)$", stmt)
        if m:
            kind, hi, lo, names = m.groups()
            declare(kind, (int(hi), int(lo)) if hi else None, names.split(","), line); continue
        m = re.match(rf"assign\s+({ID}(?:\[\d+\])?)\s*=\s*(.+)$", stmt)
        if m:
            lhs = _ref(m.group(1), line, vec)
            if lhs in defs: raise CustomError(f"Line {line}: '{lhs}' is driven more than once")
            defs[lhs] = ("assign", _parse_expr(m.group(2), line, vec), line); continue
        m = re.match(rf"(and|or|xor|nand|nor|xnor|not|buf)\b\s*(?:{ID}\s*)?\((.*)\)$", stmt)
        if m:
            g, args = m.group(1), [_ref(a, line, vec) for a in m.group(2).split(",")]
            if len(args) < 2 or (g in ("not", "buf") and len(args) != 2) or (g in GATES and len(args) < 3):
                raise CustomError(f"Line {line}: '{g}' needs an output followed by its input(s)")
            if args[0] in defs: raise CustomError(f"Line {line}: '{args[0]}' is driven more than once")
            defs[args[0]] = ("gate", g, args[1:], line); continue
        m = re.match(rf"(fa|ha|mux2|comp42)\b\s*(?:{ID}\s*)?\((.*)\)$", stmt)
        if m:
            k, args = m.group(1), [_ref(a, line, vec) for a in m.group(2).split(",")]
            nout, nin = {"fa": (2, 3), "ha": (2, 2), "mux2": (1, 3), "comp42": (3, 5)}[k]
            if len(args) != nout + nin:
                raise CustomError(f"Line {line}: '{k}' takes {nout} output(s) then {nin} input(s), got {len(args)} connections")
            mid = len(macros); macros.append((k, args[nout:], args[:nout], line))
            for j, o in enumerate(args[:nout]):
                if o in defs: raise CustomError(f"Line {line}: '{o}' is driven more than once")
                defs[o] = ("macro", mid, j, line)
            continue
        if re.match(r"(always|initial|function|task|generate|parameter|localparam|reg\b)", stmt):
            raise CustomError(f"Line {line}: '{stmt.split()[0]}' is not supported. Use gate-level assign/gate statements only.")
        raise CustomError(f"Line {line}: cannot understand: {stmt[:70]}")

    if not ins: raise CustomError("No inputs declared (use 'input ...;').")
    if not outs: raise CustomError("No outputs declared (use 'output ...;').")
    if header:
        key = lambda d: sorted(d, key=lambda n: header.index(n) if n in header else 10 ** 6)
        ins = {n: ins[n] for n in key(ins)}; outs = {n: outs[n] for n in key(outs)}

    nl = Netlist(name, "custom", 0, optimize)
    in_bits = {b for bits in ins.values() for b in bits}
    nl.buses = dict(ins)
    memo = {b: b for b in in_bits}
    memo.update({"0": "0", "1": "1"})
    mdone = {}

    def build(sig, stack=()):
        if sig in memo: return memo[sig]
        if sig in stack: raise CustomError(f"Loop in the circuit: {' -> '.join(stack[stack.index(sig):] + (sig,))}")
        if sig not in defs:
            raise CustomError(f"Signal '{sig}' is used but never driven (no assign / gate output / input).")
        d, st = defs[sig], stack + (sig,)
        if d[0] == "assign": r = ev(d[1], st)
        elif d[0] == "gate": r = gate(d[1], [build(x, st) for x in d[2]])
        else:
            mid = d[1]
            if mid not in mdone:
                k, mins, mouts, _ = macros[mid]
                v = [build(x, st) for x in mins]
                mdone[mid] = (nl.fa(*v) if k == "fa" else nl.ha(*v) if k == "ha" else
                              (nl.gate("MUX2", v[0], v[1], v[2]),) if k == "mux2" else compressors.comp42_opt(nl, v[0], v[1], v[2], v[3], v[4]))
            r = mdone[mid][d[2]]
        memo[sig] = r
        return r

    def gate(g, v):
        if g == "buf": return v[0]
        if g == "not": return nl.gate("INV", v[0])
        base = {"and": "AND2", "or": "OR2", "xor": "XOR2", "nand": "AND2", "nor": "OR2", "xnor": "XOR2"}[g]
        if len(v) == 2 and g in GATES: return nl.gate(GATES[g], v[0], v[1])
        t = nl.tree(base, v, "1" if base == "AND2" else "0")
        return nl.gate("INV", t) if g in ("nand", "nor", "xnor") else t

    def ev(n, st):
        k = n[0]
        if k == "sig": return build(n[1], st)
        if k == "const": return n[1]
        if k == "not":
            x = n[1]
            if x[0] == "bin":
                return nl.gate({"&": "NAND2", "|": "NOR2", "^": "XNOR2", "~^": "XOR2"}[x[1]], ev(x[2], st), ev(x[3], st))
            return nl.gate("INV", ev(x, st))
        if k == "bin": return nl.gate({"&": "AND2", "|": "OR2", "^": "XOR2", "~^": "XNOR2"}[n[1]], ev(n[2], st), ev(n[3], st))
        return nl.gate("MUX2", ev(n[1], st), ev(n[3], st), ev(n[2], st))     # c ? a : b

    nl.out_ports = {p: [build(b) for b in bits] for p, bits in outs.items()}
    nl.outputs = [s for bits in nl.out_ports.values() for s in bits]
    nl.port_bits = {"in": ins, "out": outs}
    return nl


# ---------------- function checking ----------------
MODES = {"add": "Adder", "sub": "Subtractor", "mul_u": "Multiplier (unsigned)", "mul_s": "Multiplier (signed)",
         "expr": "My own formula", "none": "Don't check"}
FAMILY = {"add": "add", "sub": "sub", "mul_u": "mul_u", "mul_s": "mul_s"}
_OK = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Compare, ast.Name, ast.Constant, ast.Load, ast.Add, ast.Sub,
       ast.Mult, ast.Mod, ast.BitAnd, ast.BitOr, ast.BitXor, ast.LShift, ast.RShift, ast.USub, ast.Invert,
       ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)


def width(nl):
    first = next(iter(nl.buses.values()), [])
    return len(first)


def configure(nl, mode, expr=None):
    nl.mode, nl.mask, nl.golden, nl.expr_code = mode, None, None, None
    ins = list(nl.buses.items()); W = len(nl.outputs)
    if mode in ("add", "sub", "mul_u", "mul_s"):
        if len(ins) < 2: raise CustomError("To check this function the design needs at least two input ports (the two operands).")
        (an, asg), (bn, bsg) = ins[0], ins[1]; n = len(asg)
        if len(bsg) != n:
            raise CustomError(f"Operands '{an}' and '{bn}' must have the same width ({n} vs {len(bsg)} bits).")
        cin = ins[2][0] if mode == "add" and len(ins) > 2 and len(ins[2][1]) == 1 else None
        if len(ins) > (3 if cin else 2):
            raise CustomError("Too many input ports for this check; choose 'My own formula' instead.")
        full = (1 << W) - 1
        if mode == "add":   nl.golden, nl.mask = (lambda v: v[an] + v[bn] + (v[cin] if cin else 0)), full
        elif mode == "sub": nl.golden, nl.mask = (lambda v: v[an] - v[bn]), (1 << n) - 1
        elif mode == "mul_u": nl.golden, nl.mask = (lambda v: v[an] * v[bn]), full
        else:
            sg = lambda x: x - (((x >> (n - 1)) & 1) << n)
            nl.golden, nl.mask = (lambda v: sg(v[an]) * sg(v[bn])), full
    elif mode == "expr":
        names = set(nl.buses) | set(nl.out_ports)
        try: tree = ast.parse((expr or "").strip(), mode="eval")
        except SyntaxError: raise CustomError("The formula is not valid. Example:  s + 2*c == x0 + x1 + x2")
        for node in ast.walk(tree):
            if not isinstance(node, _OK): raise CustomError(f"The formula may only use numbers, port names and + - * % & | ^ << >> ~ == != < <= > >= (found {type(node).__name__}).")
            if isinstance(node, ast.Name) and node.id not in names:
                raise CustomError(f"Unknown name '{node.id}' in the formula. Available: {', '.join(sorted(names))}")
            if isinstance(node, ast.Constant) and not isinstance(node.value, int): raise CustomError("Only whole numbers are allowed in the formula.")
            if isinstance(node, ast.Compare) and len(node.ops) != 1: raise CustomError("Use one comparison only, e.g.  left == right")
        nl.expr_code = compile(tree, "<formula>", "eval")
    return nl


def verify_custom(nl, N=3000):
    """Returns dict(ok, checked, tested, bad, example)."""
    mode = getattr(nl, "mode", "none")
    if mode == "none": return dict(ok=True, checked=False, tested=0, bad=0, example=None)
    data, N = make_inputs(nl, N, seed=1)
    v = simulate(nl, data, N)
    ins = {p: to_int([data[s] for s in sigs]) for p, sigs in nl.buses.items()}
    outs = {p: to_int([v[s] for s in sigs]) for p, sigs in nl.out_ports.items()}
    if mode == "expr":
        try: res = eval(nl.expr_code, {"__builtins__": {}}, {**ins, **outs})
        except Exception as e: raise CustomError(f"The formula could not be evaluated: {e}")
        bad = np.broadcast_to(~np.asarray(res, dtype=bool), (N,))
        exp = got = None
    else:
        got = to_int([v[o] for o in nl.outputs]); exp = nl.golden(ins)
        bad = np.array([(int(g) & nl.mask) != (int(e) & nl.mask) for g, e in zip(got, exp)])
    nb = int(bad.sum()); ex = None
    if nb:
        i = int(np.argmax(bad))
        ex = ", ".join(f"{p}={int(a[i]) if hasattr(a, '__len__') else int(a)}" for p, a in {**ins, **outs}.items())
        if exp is not None:
            ex += f"  (expected {int(exp[i]) & nl.mask}, got {int(got[i]) & nl.mask})"
    return dict(ok=nb == 0, checked=True, tested=N, bad=nb, example=ex)


# ---------------- export (any built-in design -> Verilog) ----------------
def export_verilog(nl, name="design"):
    nl = nl.pruned()
    ports, wmap = [], {}
    for bus, sigs in nl.buses.items():
        if len(sigs) == 1: wmap[sigs[0]] = bus; ports.append(f"input {bus};")
        else:
            ports.append(f"input [{len(sigs) - 1}:0] {bus};")
            for i, s in enumerate(sigs): wmap[s] = f"{bus}[{i}]"
    ref = lambda s: {"0": "1'b0", "1": "1'b1"}.get(s, wmap.get(s, s))
    W = len(nl.outputs)
    lines = [f"module {name} ({', '.join(b for b in nl.buses)}, y);"] + ["  " + p for p in ports]
    lines.append(f"  output [{W - 1}:0] y;")
    lines += [f"  wire {o};" for o, _, _ in nl.gates]
    expr = {"INV": "~{0}", "AND2": "{0} & {1}", "OR2": "{0} | {1}", "XOR2": "{0} ^ {1}", "XNOR2": "~({0} ^ {1})",
            "NAND2": "~({0} & {1})", "NOR2": "~({0} | {1})", "MUX2": "{0} ? {2} : {1}"}
    for o, t, i in nl.gates:
        lines.append(f"  assign {o} = {expr[t].format(*[ref(x) for x in i])};")
    lines += [f"  assign y[{k}] = {ref(s)};" for k, s in enumerate(nl.outputs)]
    return "\n".join(lines + ["endmodule", ""])


# ---------------- examples ----------------
EXAMPLES = {
    "4-bit ripple-carry adder (full-adder blocks)": ("add", """// 4-bit adder built from full-adder blocks
module my_adder (a, b, cin, s, cout);
  input [3:0] a, b;
  input cin;
  output [3:0] s;   // sum bits first ...
  output cout;      // ... then carry-out (last output = most significant)
  wire c1, c2, c3;
  fa u0 (s[0], c1, a[0], b[0], cin);
  fa u1 (s[1], c2, a[1], b[1], c1);
  fa u2 (s[2], c3, a[2], b[2], c2);
  fa u3 (s[3], cout, a[3], b[3], c3);
endmodule
"""),
    "4-bit carry-lookahead adder (explicit equations)": ("add", """// 4-bit carry-lookahead adder
module cla4 (a, b, cin, s, cout);
  input [3:0] a, b;
  input cin;
  output [3:0] s;
  output cout;
  wire [3:0] p, g;
  wire c1, c2, c3;
  assign p[0] = a[0] ^ b[0];  assign g[0] = a[0] & b[0];
  assign p[1] = a[1] ^ b[1];  assign g[1] = a[1] & b[1];
  assign p[2] = a[2] ^ b[2];  assign g[2] = a[2] & b[2];
  assign p[3] = a[3] ^ b[3];  assign g[3] = a[3] & b[3];
  assign c1 = g[0] | (p[0] & cin);
  assign c2 = g[1] | (p[1] & g[0]) | (p[1] & p[0] & cin);
  assign c3 = g[2] | (p[2] & g[1]) | (p[2] & p[1] & g[0]) | (p[2] & p[1] & p[0] & cin);
  assign cout = g[3] | (p[3] & g[2]) | (p[3] & p[2] & g[1]) | (p[3] & p[2] & p[1] & g[0]) | (p[3] & p[2] & p[1] & p[0] & cin);
  assign s[0] = p[0] ^ cin;
  assign s[1] = p[1] ^ c1;
  assign s[2] = p[2] ^ c2;
  assign s[3] = p[3] ^ c3;
endmodule
"""),
    "2x2 multiplier (AND gates + half adders)": ("mul_u", """module mul2 (a, b, p);
  input [1:0] a, b;
  output [3:0] p;
  wire t01, t10, t11, c;
  and (p[0], a[0], b[0]);
  and (t01, a[0], b[1]);
  and (t10, a[1], b[0]);
  and (t11, a[1], b[1]);
  ha h0 (p[1], c, t01, t10);
  ha h1 (p[2], p[3], t11, c);
endmodule
"""),
}
