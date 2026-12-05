"""Learn page: metric definitions, architecture catalogue, netlist reference and methodology."""
import pandas as pd
import streamlit as st

from arithsim import custom, designs, info
from ui.common import KINDS, default_panel, page_header, set_panel

METHOD = """
**Generation.** Each architecture is built as a gate-level netlist. Constant folding and structural hashing remove redundant
logic, and unused gates are pruned.

**Verification.** Every design is checked against a golden model: exhaustively for small widths, otherwise with random and
corner-case vectors (long carry chains included). Designs that fail are excluded from rankings.

**Delay.** Load-aware static timing: intrinsic delay plus drive resistance times the load of the fanout. The critical path is reported.

**Power.** Switching activity from random-vector simulation, 0.5 x toggle rate x C x Vdd^2 x f, plus leakage.

**Ranking.** Pareto front over delay, area and power, then TOPSIS (or a weighted sum) with adjustable weights. A single-goal
priority ranks directly by that metric.

**Limits.** Without a Liberty file the cell numbers are illustrative, so rankings and trends are meaningful but absolute
values are not. Power is zero-delay (no glitches). Carry-skip appears slower than it is because static timing counts a path
that never switches.
"""


def render():
    st.session_state["seen_learn"] = True
    page_header("Learn", "Definitions, architecture descriptions, the netlist format and how the analysis works.")
    t_met, t_arch, t_net, t_how = st.tabs(["Metrics", "Architectures", "Netlist reference", "Methodology"])
    with t_met:
        st.table(pd.DataFrame({"Term": list(info.METRICS), "Meaning": list(info.METRICS.values())}))
    with t_arch:
        kind = st.segmented_control("Circuit", list(KINDS), format_func=KINDS.get, key="learn_kind") or "add"
        st.table(pd.DataFrame([{"Design": info.pretty(a), "What it is": info.describe(kind, a)} for a in designs.archs(kind, True)]))
    with t_net:
        st.markdown("Supported gate-level Verilog subset:")
        st.markdown("- `input`, `output`, `wire`, scalars and `[H:L]` buses\n- `assign x = expr;` with `~ & | ^ ~^ ?:` and `1'b0` / `1'b1`\n"
                    "- gates: `and or xor nand nor xnor not buf`\n- blocks: `fa(sum,cout,a,b,cin)`, `ha(sum,carry,a,b)`, `mux2(out,sel,d0,d1)`, "
                    "`comp42(sum,carry,cout,x1,x2,x3,x4,cin)`\n- one bit per operand: write `a[0]`\n"
                    "- not supported: `always` blocks and the `+ - *` operators\n"
                    "- the first two inputs are the operands; list sum bits first and the carry-out last in the outputs")
        name = next(iter(custom.EXAMPLES))
        st.markdown(f"Example: {name}")
        st.code(custom.EXAMPLES[name][1], language="verilog")
    with t_how:
        st.markdown(METHOD)
    set_panel(default_panel("learn"))
