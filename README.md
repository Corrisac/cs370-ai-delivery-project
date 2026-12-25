# CS-370 AI: Autonomous Delivery Agent (OEL) & Smart City Delivery Control Tower (Project)

**Instance:** `6a5c84de` (CMS IDs: `510557`, `506616`, `509042`)  
**Group Members:** Syed Muhammad Ali Jawwad (`510557`) | Muhammad Aashir Aslam (`506616`) | Ameer Usman (`509042`)

One repository powers both the **Open Ended Lab (OEL)** and the **Semester Project**, because every project task directly reuses the OEL route planner (`plan(start, goals)` and `cost(a, b)` in `delivery/api.py`).

---

## Instance Summary (`6a5c84de`)

Generated deterministically via `python oel_instance.py --project 510557 506616 509042` (saved in `instance.json`).

| Layer | Key Settings |
|---|---|
| **City (OEL)** | `22 × 22` grid (`96` blocked walls), terrain costs `road=2`, `grass=5`, `mud=6`, `ford=7`, depot `(10, 11)`, stops `(15, 1)`, `(21, 17)`, `(0, 1)` |
| **Twists** | Assigned: `teleport_tunnels` (`T1: (18,2)↔(12,18)`, `T2: (15,6)↔(20,13)`, jump cost `3`) & `fog_partial_observability` (`radius=2`, `5×5` view). Custom approved: melting ice cream on `(0, 1)` (`+1`/move until delivered) |
| **Task 1 — Rival** | `interceptor` rival, search depth `5`, slip probability `0.27` |
| **Task 2 — Fleet CSP** | `5` vans, capacity `7`, `10` slots, `3`-slot windows, `1` charging bay, `53` daily / `128` stress parcels, special classes `hazmat` & `cold_chain`, tunnels shut in slots `0, 3, 6, 9` |
| **Task 3 — Risk BN** | `7` nodes, `8` edges (`zone`, `weather`, `rush_hour`, `vehicle_condition`, `public_event`, `congestion`, `delay`), extra causes `public_event` & `vehicle_condition`, `λ = 1.2`, `10,000` simulator runs |
| **Task 4 — Disruptions** | Slot `2`: `rival_swarm` (`3`), Slot `4`: `vehicle_breakdown` (van `1`), Slot `7`: `rush_parcel` (`6`) |

---

## Setup

Requires Python 3.13 (pinned versions in `requirements.txt`):

```powershell
python -m venv .venv
.venv\Scripts\activate          # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
```

Run commands with the virtual environment activated, or invoke `.venv\Scripts\python.exe` directly.

---

## Reproduce All Results

```powershell
python run_all.py             # Full OEL + Semester Project
python run_all.py oel         # OEL only (~4 min)
python run_all.py viva        # OEL Parts A + B on our city only (~35 s), for live changes
python run_all.py project     # All project tasks (~9 min)
python run_all.py task1       # Task 1: rival game (Minimax / Alpha-Beta, ~2 min)
python run_all.py task2       # Task 2: fleet scheduling CSP (~5 min)
python run_all.py task3       # Task 3: Bayesian delay-risk network (~10 s)
python run_all.py task4       # Task 4: C0/C1/C2 over 40 days + dispatcher tests (~2 min)
python run_all.py dispatcher  # Only the 10 dispatcher test requests (<1 min)
streamlit run dashboard.py    # Interactive 6-tab control-tower dashboard
```

Outputs are written to `results/oel/` and `results/project/`. Every table, plot, console log, and dashboard screen includes the member stamp from `members.py`.

---

## Deliverables & Reports

All reports and slide decks live in `report/`:

- `CS370_OEL_Report.pdf` / `.docx` — 5-page IEEE report (OEL)
- `CS370_Semester_Project_Report.pdf` / `.docx` — 9-page IEEE report (Semester Project)
- `CS370_Semester_Project_Slides.pptx` — 23-slide presentation deck
- `CS370_Walkthrough_Slides.pptx` — 7-slide technical walkthrough deck

Rebuild Word documents and slides from source (PDFs are exported from Word):

```powershell
node report/build_report.js
node report/build_report.js report/content_oel.js report/CS370_OEL_Report.docx
node report/build_deck.js
node report/build_deck.js --short
```

---

## LLM Dispatcher (Optional Groq Keys)

To enable the live LLM dispatcher (`openai/gpt-oss-120b`), add a git-ignored `.env` file in the repository root:

```env
GROQ_API_KEY=your-key-here
# Optional rotation keys for higher free-tier headroom:
# GROQ_API_KEY_2=your-second-key
# GROQ_MODEL=openai/gpt-oss-120b
```

- When `GROQ_API_KEY` is missing, both `run_all.py` and `dashboard.py` fall back cleanly to the offline keyword-based `RuleDispatcher`.
- When the daily free-tier limit is exhausted on all keys, the dashboard falls back to `openai/gpt-oss-20b`; `run_all.py` tests never switch models and skip LLM calls instead.

---

## Changing a Parameter at the Viva

Edit `OVERRIDES` in `settings.py` — every module (`run_all.py`, `dashboard.py`, `plan()`, and `cost()`) reads it automatically:

```python
OVERRIDES = {"terrain_cost": {"mud": 9}}
OVERRIDES = {"delivery_stops": [[15, 1], [21, 17], [0, 2]], "fog_radius": 3}
OVERRIDES = {"fleet_size": 4, "vehicle_capacity": 5, "risk_lambda": 2.0}
OVERRIDES = {"disruptions": [{"slot": 3, "type": "depot_outage", "target": 2}]}
```

Invalid names or impossible values fail fast with a descriptive error. Runs with non-empty `OVERRIDES` write to `results_viva/` (git-ignored) so the reported outputs in `results/` are never overwritten. Reset `OVERRIDES = {}` afterward.

---

## Architecture & File Map

| Path | Responsibility |
|---|---|
| `oel_instance.py` | Instructor's deterministic instance generator (unchanged) |
| `settings.py` | Single place (`OVERRIDES`) for live viva parameter changes |
| `members.py` | Group names, CMS IDs, and required `STAMP` string |
| `delivery/instance.py` | Loads city, attaches twist defaults, validates overrides |
| `delivery/costmap.py` | Vectorised NumPy vs Python-loop cost map and benchmark (Part A.1) |
| `delivery/reflex.py` | Simple reflex agent loop proof across all 24 tie-breaks (Part A.4) |
| `delivery/problem.py` | Unified search formulation: state `(row, col, mask)`, actions, step cost |
| `delivery/search.py` | From-scratch `BFS`, `UCS`, `DLS`, `IDS`, `Greedy`, and `A*` |
| `delivery/heuristics.py` | Custom `PTM` heuristic (Floyd–Warshall + Held–Karp), baselines, ablation variants |
| `delivery/checks.py` | Backward Dijkstra `h*` computation and admissibility/consistency verification |
| `delivery/fog.py` | Model-based fog agent planning and replanning on its belief map |
| `delivery/partb.py`, `partc.py` | Part B single-city studies and Part C 21-city CI benchmarks |
| `delivery/api.py` | Shared project entry points: `plan(start, goals)` and `cost(a, b)` |
| `delivery/rival.py`, `task1.py` | Task 1: interceptor game, from-scratch Minimax & Alpha-Beta, weight tuning |
| `delivery/fleet.py`, `task2.py` | Task 2: CSP model (a)–(f), backtracking (MRV + FC), min-conflicts |
| `delivery/risk.py`, `task3.py` | Task 3: 7-node BN, simulator, `count_cpts`, `pgmpy` exact VE, rejection sampling |
| `delivery/control.py`, `task4.py` | Task 4: daily simulation loop, disruptions, paired `C0`/`C1`/`C2` evaluation |
| `delivery/dispatcher.py` | Task 4: 4 tools, strict pre-execution validator, Groq & offline rule dispatchers |
| `delivery/viz.py` | Stamped matplotlib map, route, and schedule visualizations |
| `dashboard.py`, `ui/`, `.streamlit/` | 6-tab Streamlit dashboard (map replay, schedule, risk, rival, dispatcher, evidence) |
| `docs/` | Detailed write-ups for OEL Parts A–C and Project Tasks 1–4 |
| `instance.json` | Saved output of `oel_instance.py --project` for our CMS IDs |

Assignment brief PDFs are stored in the repository root.

---

## Troubleshooting

- **Windows encoding errors:** `run_all.py` reconfigures stdout to UTF-8 automatically; if calling modules directly, set `PYTHONIOENCODING=utf-8`.
- **Missing `pgmpy` / `streamlit` / `groq`:** Confirm `.venv` is activated before running commands.
- **Dashboard LLM errors or rate limits:** Switch the engine toggle in tab `05 — Dispatcher` to `Rules · offline`, or add additional `GROQ_API_KEY_N` entries to `.env`.
