# BitForge: arithsim

Arithmetic-circuit architecture comparison tool. This repository is the application behind the BitForge sign-in gateway
(`bitforge-gateway`): visitors and staff sign in there, then the gateway opens this app. See "Access control" below.

Compare arithmetic-circuit architectures (adders, subtractors, multipliers, compressors)
on delay, area, power, PDP, EDP, ADP, PADP, then rank them and get a written conclusion.

    python -m arithsim list                      # all architectures
    python -m arithsim selftest                  # verify every design vs golden models
    python -m arithsim compare add 16            # rank all 16-bit adders
    python -m arithsim compare mul_u 16 --preset high_speed --plot mul16.png --report mul16.md
    python -m arithsim compare mul_u 8 --approx  # include approximate multipliers (+ NMED/MRED)
    python -m arithsim compare cmp               # compressors / counters
    python -m arithsim compare add 32 --weights delay=3,area=1,power=2
    python -m arithsim compare add 16 --lib path/to/cells.lib   # real cell data (Liberty)
    python -m arithsim libinfo path/to/cells.lib                # what was extracted per gate type
    pip install streamlit pandas matplotlib numpy && streamlit run app.py   # web UI

Kinds: add, sub, mul_u, mul_s, cmp.  Presets: balanced, high_speed, low_power, low_area, min_pdp.
Multiplier names are "<reducer>+<final adder>", e.g. dadda+kogge_stone.

## Web UI (python -m streamlit run app.py)
Application layout: a left sidebar for navigation, the page in the centre, a context panel on the right (can be hidden
from the top bar), and a help menu. The signed-in user and sign-out are at the bottom of the sidebar.

| Page | Purpose |
|---|---|
| Overview | Key figures, shortcuts, recent activity, getting-started checklist, 3D bit-lattice banner |
| Architecture explorer | Pick circuit, priority and width; ranked comparison with winner card, reasons, chart and full analysis |
| Custom design | Verilog editor, function check, measurements, rank against the built-ins, save to library |
| Library | Saved designs; side-by-side comparison with percentage change against a baseline |
| Assistant | Chat about the results on screen, metrics and architectures; Ask AI in the top bar sends the current page as context |
| Learn | Metric definitions, architecture catalogue, netlist reference, methodology |
| Feedback | Rating and comments form (also available from the top bar) |
| Settings | Explorer defaults, power-analysis options, global Liberty cell library, clear or reset data |
| Account | Identity from the BitForge gateway, session lifetime, sign-out |
| System | Admin and Developer only: environment details and engine self-test |

Code layout: `app.py` (shell and router), `theme.py` (stylesheet, 3D scene, card tilt), `gate.py` (access check),
`config.py` (settings lookup and AI provider selection), `feedback.py` (feedback storage), `ui/` (one module per page, shared
helpers in `ui/common.py`), `arithsim/` (analysis engine; `arithsim/assistant.py` is the assistant engine and
`arithsim/providers.py` the Gemini and Anthropic model calls).
`python tests/ui_smoke.py` renders every page without a browser.

## Assistant and feedback
**Assistant.** Open it from the sidebar, or choose **Ask AI** (top bar) or **Explain this page** (info panel) on any page. The
current page's figures are shared with the assistant as context. Two engines sit behind one entry point:
- Built-in knowledge base (default, no external service): explains the page and its terms, compares architectures and
  answers from the metric definitions, architecture catalogue and methodology notes.
- AI model (optional): the same context and the most relevant notes are sent to Google Gemini (preferred when its key is set)
  or to the Anthropic Messages API. The model is told not to invent numbers and to answer only about BitForge. If the call
  fails, the knowledge base answers instead. The question and the page figures are sent to the provider, which the
  Assistant page states.

**Feedback.** A form in the top bar and on the Feedback page: rating (1 to 5), topic and comments (up to 2000 characters, five
entries per session). Entries are inserted into a Supabase table with an insert-only policy, together with the name, email and
role from the sign-in. Without storage settings the entry is kept for the session only.

Optional settings (Streamlit secrets or environment variables):

| Name | Purpose |
|---|---|
| `GEMINI_API_KEY` | Enables Google Gemini answers (key from Google AI Studio) |
| `GEMINI_MODEL` | Gemini model name (default `gemini-3.5-flash`) |
| `ANTHROPIC_API_KEY` | Enables Anthropic Claude answers |
| `ANTHROPIC_MODEL` | Claude model name (default `claude-haiku-5-5`) |
| `ASSISTANT_PROVIDER` | `gemini` or `anthropic`: choose explicitly when both keys are set (Gemini is the default) |
| `ASSISTANT_MAX_REQUESTS` | AI model requests per session (default 30) |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY` | Feedback storage: project URL and publishable key. Run `setup/feedback.sql` once |

## Test your own architecture
Web UI: open **Custom design** and paste a gate-level Verilog netlist (or load an example / upload a .v file).
1. Choose what it computes (adder, subtractor, multiplier, or your own formula). The design is checked against that function;
   a failure reports an input that breaks it.
2. Read the measurements: delay, area, power, energy, gate count, logic depth, critical path, and the rank against the
   built-in designs of the same width.
3. Name the design and **Save to library**. The library lives in the browser session.
4. Open the **Library** to compare saved designs: select designs, optionally add built-in architectures, choose a baseline.
   The view shows absolute values, percentage change versus the baseline, a speed-vs-size chart and each critical path.
5. In the **Architecture explorer**, saved designs of the same function and width are ranked together with the built-ins
   (Customize, Include my saved designs).

CLI:  python -m arithsim custom examples/my_cla4.v --check add

Netlist subset: input/output/wire (scalars and [H:L] buses), `assign x = expr;` with ~ & | ^ ~^ ?: and 1'b0/1'b1,
gates (and or xor nand nor xnor not buf), blocks `fa(sum,cout,a,b,cin)`, `ha(sum,carry,a,b)`, `mux2(out,sel,d0,d1)`,
`comp42(sum,carry,cout,x1,x2,x3,x4,cin)`. One bit per operand: write a[0]. No always blocks or + - * operators.
First two inputs are the operands; list sum bits first and carry-out last in the outputs.
From a circuit-diagram image: give the image to Claude and ask for an arithsim Verilog netlist.
Your design is measured exactly as written; built-ins are auto-simplified, so tick "Simplify" for equal terms.
Any built-in design can be exported as Verilog from the Details tab (round-trip tested on all 49 8-bit designs).

## How it works
- gen: builds a gate-level netlist (constant folding + structural hashing, dead logic pruned)
- verify: exhaustive (small) or random+corner vectors vs a golden model; failures are excluded from ranking
- delay: load-aware static timing (intrinsic + drive x fanout cap), critical path reported
- power: 0.5 * toggle-rate * C * Vdd^2 * f from random-vector simulation, plus leakage
- rank: Pareto front (delay/area/power) + TOPSIS (or weighted sum) with adjustable weights

## Liberty support
`liberty.py` matches cells to gate types by Boolean function (names don't matter), picks the smallest
drive strength of each, and fits the NLDM delay tables to `delay = d0 + R*load` at a mid-range slew.
Area, leakage, input cap and Vdd come straight from the file. Gate types the library lacks keep
placeholder values (reported). Output-pin parasitic cap is estimated as 0.5 x input cap.
`examples/mini45_synthetic.lib` is a SYNTHETIC file for testing the parser, not a real library. It is not stored in the
repository; generate it from the repository root with `python examples/make_mini_lib.py`.

## Known limits (v0.2)
- Cell numbers in netlist.LIB are placeholders: trust relative rankings, not absolute ps/uW.
- Power is zero-delay (no glitches). Carry-skip shows a pessimistic delay (false path in STA).
- Booth radix-4 needs an even width.

## Next steps
Glitch-aware power, custom (user-supplied) architectures, Yosys/OpenSTA verification of the top 3, more architectures (carry-save, 5:2/7:2 compressors, dedicated borrow subtractor, Ling/sparse-tree adders).

## Access control (BitForge gateway)
The app runs only for users who have passed the gateway. The check is enforced server-side in `gate.py`
(called at the top of `app.py`), not in the browser.

    login.html --> index.html --POST /api/handoff--> <app URL>/?t=<token> --GET /api/me--> app (signed in)

1. The user signs in on the gateway (visitor form, or Admin / Developer credentials).
2. The gateway's `index.html` requests a 2-minute handoff token from `/api/handoff` and redirects to this app with `?t=<token>`.
3. `gate.require_login()` validates the token with the gateway's `/api/me`, stores the user in the Streamlit session
   (8-hour lifetime) and removes the token from the URL. Without a valid token the app shows a sign-in prompt and stops.
4. The app never holds the gateway's `SESSION_SECRET`; token signing and validation stay on the gateway.

Configuration (Streamlit secret or environment variable):

| Name | Value | Purpose |
|---|---|---|
| `GATEWAY_URL` | `https://bitforge-gateway.vercel.app` | Gateway base URL used for token validation and sign-in links |
| `BITFORGE_AUTH` | `off` | Local development only: skips the check. Leave unset in production |

If `GATEWAY_URL` is missing and `BITFORGE_AUTH` is not `off`, the app stays locked.

## Deployment (Streamlit Community Cloud)
1. share.streamlit.io: New app, select this repository, branch `main`, main file `app.py`.
2. App settings, Secrets: `GATEWAY_URL = "https://bitforge-gateway.vercel.app"` (template: `.streamlit/secrets.toml.example`).
3. Copy the deployed app URL into `APP_URL` in the gateway's `index.html`, commit, and let Vercel redeploy.
4. Gateway environment: `SESSION_SECRET` must be set on Vercel (used to sign handoff tokens).

## Local development
    pip install -r requirements.txt
    BITFORGE_AUTH=off python -m streamlit run app.py     # Windows PowerShell: $env:BITFORGE_AUTH="off"

## Tests
    python -m arithsim selftest      # every design vs its golden model
    python tests/ui_smoke.py         # every page: flow with stand-ins for streamlit/altair
    python tests/gate_test.py        # access check: valid / expired / missing token, unreachable gateway, sign-out
    python tests/assistant_test.py   # assistant engine, model-call fallback, feedback storage, settings lookup
    python tests/providers_test.py   # Gemini request/response handling, provider routing and selection
