"""Writes mini45_synthetic.lib: a SYNTHETIC Nangate-style Liberty file with known delay
parameters, used to test the parser. Not a real technology library."""
SLEW = [5, 10, 20, 40, 80, 160, 320]            # ps
LOAD = [0.4, 0.8, 1.6, 3.2, 6.4, 12.8, 25.6]    # fF
# name: (area, function, pins, d0_ps, R_ps_per_fF, cin_fF, leak_nW, out_pin)
CELLS = [
    ("INV_X1",   0.532, "!A",                 ["A"],            8, 3.5, 1.7, 14.0, "ZN"),
    ("INV_X2",   0.798, "!A",                 ["A"],            8, 1.8, 3.4, 28.0, "ZN"),
    ("NAND2_X1", 0.798, "!(A1 & A2)",         ["A1", "A2"],    11, 4.5, 1.6, 16.0, "ZN"),
    ("NAND2_X2", 1.330, "!(A1 & A2)",         ["A1", "A2"],    11, 2.3, 3.2, 31.0, "ZN"),
    ("NOR2_X1",  0.798, "!(A1 | A2)",         ["A1", "A2"],    13, 5.5, 1.7, 17.0, "ZN"),
    ("AND2_X1",  1.064, "A1 & A2",            ["A1", "A2"],    22, 3.6, 0.9, 20.0, "ZN"),
    ("AND2_X2",  1.330, "(A1 A2)",            ["A1", "A2"],    22, 2.0, 1.0, 26.0, "ZN"),
    ("OR2_X1",   1.064, "A1 | A2",            ["A1", "A2"],    24, 3.8, 0.9, 21.0, "ZN"),
    ("XOR2_X1",  1.596, "A ^ B",              ["A", "B"],      30, 4.8, 3.0, 38.0, "Z"),
    ("XNOR2_X1", 1.596, "!(A ^ B)",           ["A", "B"],      30, 4.8, 3.0, 38.0, "ZN"),
    ("MUX2_X1",  1.862, "(!S & A) | (S & B)", ["A", "B", "S"], 32, 4.2, 2.2, 44.0, "Z"),
]

def table(d0, R, kind):
    rows = []
    for s in SLEW:
        row = [(d0 + R * l + 0.1 * s + (1.5 if kind == "fall" else 0)) / 1000 for l in LOAD]
        rows.append('"' + ", ".join(f"{v:.5f}" for v in row) + '"')
    return rows

out = ['library (mini45_synthetic) {', '  time_unit : "1ns";', '  leakage_power_unit : "1nW";',
       '  voltage_unit : "1V";', '  nom_voltage : 1.1;', '  capacitive_load_unit (1,ff);',
       '  lu_table_template (Timing_7_7) {', '    variable_1 : input_net_transition;',
       '    variable_2 : total_output_net_capacitance;',
       f'    index_1 ("{", ".join(f"{s/1000:.4f}" for s in SLEW)}");',
       f'    index_2 ("{", ".join(str(l) for l in LOAD)}");', '  }']
for name, area, fn, pins, d0, R, cin, leak, op in CELLS:
    out += [f'  cell ({name}) {{', f'    area : {area};', f'    cell_leakage_power : {leak};']
    out += [f'    pin ({p}) {{ direction : input; capacitance : {cin}; }}' for p in pins]
    out += [f'    pin ({op}) {{', '      direction : output;', f'      function : "{fn}";']
    for p in pins:
        out += [f'      timing () {{ related_pin : "{p}";']
        for kind in ("rise", "fall"):
            rows = table(d0, R, kind)
            out += [f'        cell_{kind} (Timing_7_7) {{', '          values ( \\', ", \\\n".join("            " + r for r in rows) + ' \\', '          );', '        }']
        out += ['      }']
    out += ['    }', '  }']
out += ['  cell (DFF_X1) { area : 4.5; ff (IQ,IQN) { clocked_on : "CK"; next_state : "D"; }',
        '    pin (D) { direction : input; capacitance : 1.0; }',
        '    pin (Q) { direction : output; function : "IQ"; } }', '}']
open("examples/mini45_synthetic.lib", "w").write("\n".join(out))
print("wrote examples/mini45_synthetic.lib")