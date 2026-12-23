# CS-370 AI: Autonomous Delivery Agent (OEL) + Smart City Delivery Control Tower (Project)

Group instance `6a5c84de` (CMS IDs 510557, 506616, 509042). One repository for both, because the
project must reuse the OEL code: the shared code lives in `delivery/`, and `run_all.py` has an `oel` and a
`project` part.

## Setup

```
python -m venv .venv
.venv\Scripts\activate          # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
```

`requirements.txt` pins the versions all reported numbers were produced with (Python 3.13). Run every command below
with the environment activated, or call its Python directly: `.venv\Scripts\python.exe run_all.py viva`.

## Reproduce everything

```
python run_all.py          # OEL + project
python run_all.py oel      # OEL only (about 4 minutes)
python run_all.py viva     # OEL Parts A + B on our city only (about 35 s), for live changes
python run_all.py project  # all semester project tasks (about 9 minutes)
python run_all.py task1    # project Task 1 only: rival game (about 2 minutes)
python run_all.py task2    # project Task 2 only: fleet scheduling CSP (about 5 minutes)
python run_all.py task3    # project Task 3 only: Bayesian risk network (about 10 s)
python run_all.py task4    # project Task 4 only: C0/C1/C2 over 40 days + dispatcher tests (about 2 minutes)
python run_all.py dispatcher  # only the 10 dispatcher requests (under a minute)
streamlit run dashboard.py # the control-tower dashboard
```

Reports and slides are in `report/`: `CS370_OEL_Report`, `CS370_Semester_Project_Report` (Word and PDF),
`CS370_Semester_Project_Slides.pptx` (23 slides) and `CS370_Walkthrough_Slides.pptx` (7 slides for the 3-5 minute
walkthrough). To rebuild the Word files and slides (the PDFs are exported from Word):

```
node report/build_report.js
node report/build_report.js report/content_oel.js report/CS370_OEL_Report.docx
node report/build_deck.js
node report/build_deck.js --short
```

Outputs go to `results/oel/` and `results/project/`. Every table, figure and console line
carries the member stamp from `members.py`.

## LLM dispatcher (Groq)

Create a free key at console.groq.com, then put it in a file named `.env` in the repository root
(the file is git-ignored, so the key is never committed):

```
GROQ_API_KEY=your-key-here
```

More keys can go on extra lines (`GROQ_API_KEY_2=...`, `GROQ_API_KEY_3=...`); calls then alternate between
them, so each key's free limits last longer.

Optionally set `GROQ_MODEL` (default `openai/gpt-oss-120b`). When its free daily limit is used up on every key, the
dashboard switches to `openai/gpt-oss-20b`; the tests in `run_all.py` never switch and skip the LLM instead.
Without a key both use the rule-based dispatcher.

## Changing a parameter at the viva

Edit `OVERRIDES` in `settings.py`. Everything reads it: `run_all.py`, the dashboard, and `plan()` / `cost()`.

```python
OVERRIDES = {"terrain_cost": {"mud": 9}}
OVERRIDES = {"delivery_stops": [[15, 1], [21, 17], [0, 2]], "fog_radius": 3}
OVERRIDES = {"fleet_size": 4, "vehicle_capacity": 5, "risk_lambda": 2.0}
OVERRIDES = {"disruptions": [{"slot": 3, "type": "depot_outage", "target": 2}]}
```

Any setting of the instance or of our twists can be changed by its name; an unknown name or an impossible value
stops with a message. Then rerun `python run_all.py viva` (OEL Parts A and B), one project task, or
`streamlit run dashboard.py`. Runs with a change are written to `results_viva/` (git-ignored), so the results
behind the reports are never overwritten. Put `OVERRIDES = {}` back afterwards.

## Layout

| Path | Contents |
|---|---|
| `oel_instance.py` | Instance generator from the instructor (unchanged) |
| `settings.py` | **`OVERRIDES`: the one place to change a parameter at the viva** |
| `members.py` | Member names and CMS IDs, used for the stamp. |
| `delivery/instance.py` | Loads the city, adds our twist settings (tunnels, fog radius), applies overrides |
| `delivery/costmap.py` | Vectorised and loop cost maps, benchmark (Part A.1) |
| `delivery/reflex.py` | Simple reflex agent used to show its failure (Part A.4) |
| `delivery/viz.py` | Stamped map and route plots |
| `delivery/problem.py` | The delivery task as one search problem (state, actions, costs) |
| `delivery/search.py` | BFS, UCS, DLS, IDS, Greedy, A* (from scratch) |
| `delivery/heuristics.py` | Our PTM heuristic, baselines, inadmissible heuristic, ablation variants |
| `delivery/checks.py` | True cost-to-go and admissibility/consistency checks |
| `delivery/fog.py` | Fog agent: plans on its belief map and replans |
| `delivery/partb.py` | Part B experiments |
| `delivery/partc.py` | Part C: seeded scenarios, 95% confidence intervals |
| `docs/partC_experiments.md` | Part C write-up: scenario results, heuristic comparison, ablation |
| `docs/partA_modelling.md` | Part A write-up: PEAS, environment, agent type |
| `docs/partB_search.md` | Part B write-up: formulation, heuristic proof, results |
| `delivery/api.py` | Project entry points: `plan(start, goals)` (returns the route) and `cost(a, b)` on top of the OEL planner |
| `delivery/rival.py` | Task 1: van vs interceptor game, Minimax, Alpha-Beta, evaluation function |
| `delivery/task1.py` | Task 1 experiments: nodes per depth, weight tuning, 60 games per policy |
| `docs/project_task1_rival.md` | Task 1 write-up |
| `delivery/fleet.py` | Task 2: day generator, CSP model, backtracking (MRV, FC), min-conflicts |
| `delivery/task2.py` | Task 2 experiments: 5 solvers on 10 daily and 10 stress days |
| `docs/project_task2_fleet.md` | Task 2 write-up |
| `delivery/risk.py` | Task 3: simulator, tables by counting, pgmpy network, rejection sampling, risk-aware costs |
| `delivery/task3.py` | Task 3 experiments: queries, sampling vs exact, zone risks, route change |
| `docs/project_task3_risk.md` | Task 3 write-up |
| `delivery/control.py` | Task 4: daily simulation (schedule, routes, slips, rivals, battery, disruptions) |
| `delivery/task4.py` | Task 4: C0/C1/C2 over 40 days with paired confidence intervals |
| `delivery/dispatcher.py` | Task 4: the 4 tools, argument checks, Groq and rule dispatchers, the 10 tests |
| `dashboard.py` | Streamlit dashboard: map, routes, schedule, risk, rival game, dispatcher |
| `ui/` | dashboard design: theme CSS, the animated city map (`citymap.html`), HTML/SVG components |
| `.streamlit/config.toml` | dashboard theme |
| `docs/project_task4_system.md` | Task 4 write-up |
| `instance.json` | Output of `python oel_instance.py --project 510557 506616 509042` |

Briefs: the two PDFs in the root.
