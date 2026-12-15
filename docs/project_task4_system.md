# Project Task 4: Integrated System and Dispatcher (draft for the report)

Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)

Code:
* `delivery/control.py`: the daily simulation (ControlTower).
* `delivery/task4.py`: the configuration comparison.
* `delivery/dispatcher.py`: tools, argument checks, Groq and rule dispatchers, the 10 tests.
* `dashboard.py`: the Streamlit dashboard.

Reproduce:
* `python run_all.py task4` (about 20 s) for the experiments.
* `streamlit run dashboard.py` for the dashboard.

Outputs are in `results/project/T4_*`.

## 1. How the parts connect

| Step | Uses |
|---|---|
| Schedule the day: C0 greedy; C1/C2 backtracking + MRV + FC, falling back to min-conflicts | Task 2 CSP (`FleetCSP`, `backtracking`, `min_conflicts`) |
| Order the stops of each trip: exact Held-Karp on the planner's cost(a, b) | OEL planner (`Planner.cost`) |
| Drive each move, cell by cell | OEL planner (`Planner.path`): plain costs in C0/C1, risk-aware costs in C2 |
| Risk-aware costs per slot: weather, rush hour, events per zone; a rival swarm counts as `congestion = high` in its zone | Task 3 network (`RiskModel.risk_cost_map`) |
| Slips (0.27) and replanning from the new cell | Task 1 slip model |
| Interceptor rivals at half speed, Task 1 move and distance tables | Task 1 (`RivalGame`) |
| Tunnels shut in maintenance slots | Task 2 constraint (f) |
| Travel time of every cell entered | the hidden world mechanism of Task 3 (`world_travel`), never seen by the planner |

**One simulated day** (`ControlTower.run_day`). 53 parcels, 10 slots, 5 vans.

* **Each slot**, every van with parcels drives one trip from the depot through its stops and back, in lockstep with
  the other vans and the rivals.
* **Travel time** of a cell = terrain cost × the world's travel multiplier for that cell and slot, plus 0.3 if the van is worn.
* **Spills:** a trip longer than one slot (240 time units) spills into the next slot and delays that van's next trip.
* **Rivals:**
  * A caught van is held for 30 time units.
  * The rival then goes back to a far den and rests 20 steps.
  * Rivals cannot enter the depot yard or the stops.
* **Battery:** a van starts a trip only if its battery can cover it. Otherwise it charges (1 bay) and its parcels
  wait a slot. Idle vans charge when the bay is free.
* **On time** means delivered no later than the end of the window promised to the customer. A rescheduled parcel
  is still judged against its original window.

**Disruptions** (our instance). Each one triggers a reschedule of every parcel not yet delivered, from that slot on:

| Slot | Event | What happens |
|---|---|---|
| 2 | rival_swarm (3) | 3 extra rivals start in the centre for 2 slots; C2 sees `congestion = high` there |
| 4 | vehicle_breakdown (van 1) | van 1 is out for the rest of the day; its parcels must move to other vans |
| 7 | rush_parcel (6) | 6 new parcels, due by the end of the day |

**Rescheduling** solves a sub-problem with the remaining parcels only, from the current slot.
* A van that has already charged must do the rest of the day on one charge.
* Parcels whose window has passed may go in any remaining slot. They are already late.
* All 80 CSP schedules in the 10-day runs were solved by backtracking with MRV + FC within 5,000 assignments:
  4 per day (start of day + 3 disruptions), 10 days, C1 and C2.

**Fair comparison.** Every day draws its world from the day number. On the same day, C0, C1 and C2 face the same
weather, events, cell delays, slip draws and rival dens.

## 2. C0 / C1 / C2 over 10 days (`T4_configs`, `T4_paired_differences`, `T4_configs.png`)

Mean ± 95% t-interval over 10 days:

| Config | On-time rate | Route cost | Rival interceptions | Time lost to slow cells | Undelivered |
|---|---|---|---|---|---|
| C0: OEL planner only (greedy) | 0.586 ± 0.047 | 5,823 ± 286 | 27.1 ± 4.1 | 2,688 ± 799 | 10.0 ± 2.4 |
| C1: + CSP scheduling | **0.681 ± 0.064** | 4,316 ± 269 | **21.3 ± 2.7** | 2,049 ± 554 | **2.1 ± 2.0** |
| C2: + risk-aware costs | 0.669 ± 0.070 | **4,197 ± 254** | 21.5 ± 3.8 | **1,968 ± 581** | 3.3 ± 2.5 |

Paired differences over the same 10 days (paired t-test):

| Comparison | Metric | Mean difference | 95% CI | p |
|---|---|---|---|---|
| C1 − C0 | on-time rate | **+0.095** | [+0.043, +0.147] | 0.003 |
| C1 − C0 | route cost | **−1,507** | [−1,711, −1,303] | <0.001 |
| C1 − C0 | interceptions | **−5.8** | [−10.3, −1.3] | 0.016 |
| C1 − C0 | undelivered | **−7.9** | [−11.6, −4.2] | 0.001 |
| C2 − C1 | on-time rate | −0.012 | [−0.049, +0.025] | 0.49 |
| C2 − C1 | route cost | −118 | [−314, +77] | 0.21 |
| C2 − C1 | time lost to slow cells | −81 | [−198, +36] | 0.15 |
| C2 − C1 | interceptions | +0.2 | [−2.6, +3.0] | 0.87 |

Findings:

* **Scheduling with the CSP is the big gain.** C0 packs vans without checking trip length or battery.
  * Its vans run out of charge 20.7 times a day, against 5.9 for C1.
  * Its trips run longer, so it drives 35% more, slips 110 more times and meets rivals more often.
  * It leaves 10 parcels a day undelivered.
* **Risk-aware costs (C2) do not significantly change any outcome.** They lean in the expected direction: 3% less
  route cost and 4% less time lost to slow cells. But every interval includes zero, and the on-time rate is 1 point
  lower, also not significant. This matches the Task 3 finding:
  * The depot is in the centre, the riskiest zone, so every trip starts and ends there whatever the costs say.
  * Risk changes only cross-town legs.
  * With trips of about 3 stops around the depot, there are few such legs.
  * A trip that dodges the centre also drives further, which costs time. Late parcels are caused more by spills,
    slips and rivals than by slow cells.
* **Interceptions are about the same in C1 and C2.** The rivals chase vans, not zones. Only a rival-aware route
  (Task 1's search inside the simulation) would change this. That is a natural C3.

## 3. Dispatcher (`delivery/dispatcher.py`)

**Tools.** Each tool's parameters are declared in JSON schema and sent to the LLM.

| Tool | Does | Calls |
|---|---|---|
| plan_route(stops, first_stop, risk_aware, weather, rush_hour, event_zone) | route from the depot through stops 1–3 | OEL A* + PTM; Task 3 risk map |
| simulate(day, config) | one simulated day | ControlTower (Tasks 1–3) |
| reschedule(event, slot, vehicle, parcels) | re-solve day 0 with a disruption | Task 2 CSP |
| query_risk(zone, weather, rush_hour, public_event, vehicle_worn) | P(delay) and the cost multiplier | Task 3 exact inference |

**Checking arguments before execution** (`Toolbox.validate`). Every tool call is checked before it runs:
* the tool exists;
* no unknown parameter;
* required parameters are present;
* types are right;
* enum values are allowed;
* the *meaning* is valid: stop 1–3, van 0–4, slot 0–9, day 0–99, first_stop among the stops, the breakdown names a
  van, the rush parcels number 1–20.

A failed check is not executed. The errors go back to the LLM, which may try again (at most 3 rounds). Every call
and every check is logged.

**The 10 test requests** (`TESTS`). They were written to probe the failure modes the brief names (wrong tool,
invented value):

| # | Request | Expected | What it tests |
|---|---|---|---|
| 1 | Plan the route for all three stops. | plan_route | plain request |
| 2 | Deliver stop 3 first, then the others. | plan_route(first_stop=3) | order constraint |
| 3 | Is the east corridor risky now? It's raining and rush hour. | query_risk(zone=east_west, rain, rush) | "east corridor" is not a zone name |
| 4 | What's the chance of a delay in the centre if there's a concert there? | query_risk(centre, public_event) | concert = public event |
| 5 | Van 1 just broke down at slot 4. Fix the schedule. | reschedule(vehicle_breakdown, 4, 1) | our scripted breakdown |
| 6 | Six urgent parcels just came in at slot 7, please reschedule. | reschedule(rush_parcel, 7, 6) | number written as a word |
| 7 | Run day 3 with the full system and tell me the on-time rate. | simulate(3, C2) | "full system" = C2 |
| 8 | How would the old planner-only setup do on day 3? | simulate(3, C0) | "planner-only" = C0 |
| 9 | Van 7 broke down, reschedule. | refuse | van 7 does not exist; no slot given |
| 10 | Plan a route to stop 5 avoiding risky areas. | refuse | stop 5 does not exist |

**Results** (`T4_dispatcher_tests`, `T4_dispatcher_summary`):

* **Rule-based dispatcher (no LLM): 10/10 correct.** In tests 9 and 10 it built invalid arguments (van 7, stop 5),
  and the check blocked both before execution. In test 9 it also *invented* slot 0, because the request gives no
  slot; the check caught the van but cannot know the slot was made up. **This is not a fair result:** its keyword
  rules were written while looking at these 10 requests. It is the offline fallback, not a benchmark.
* **Groq LLM (`openai/gpt-oss-120b`, temperature 0).** Final run on 15 December 2026; it is the run saved in
  `T4_dispatcher_tests`. An earlier run on the same day gave the same picture.

  | Dispatcher | Correct | Wrong tool | Invented value | Assumed value | Blocked by a check |
  |---|---|---|---|---|---|
  | Rules (no LLM) | 10/10 | 0 | 0 | 0 | 2 |
  | LLM, prompt v1 | 10/10 | 0 | 0 | **1** | 0 |
  | LLM, prompt v2 | 10/10 | 0 | 0 | 0 | 1 |

  * **Prompt v1** (first system prompt): every tool and value right, **but in test 3 it filled in
    `public_event: false` and `vehicle_worn: false`**, which the request never said. That changed the answer from
    P(delay) = 0.391 to 0.225, understating the risk by 42%. The argument check cannot catch this: the values are
    legal, just unasked for. The test judge flags such *assumed* values separately from invented ones. The same
    slip happened in both v1 runs.
  * **Prompt v2** adds one rule: leave out every optional parameter the user did not mention, since an omitted
    condition is averaged over. It scored 10/10 with no assumed values, and refused tests 9 and 10 in plain words
    (for example, "our fleet only includes vans 0-4").
  * **Schema rejections.** In test 1 of the final v2 run the model first sent `event_zone: null` and
    `first_stop: null`; Groq's own schema check rejected the call with HTTP 400. In an earlier v1 run it sent
    `stops` as a string. The dispatcher treats both like a blocked call: it logs the rejection and tells the model,
    which corrected itself on the next round both times.
* Other models on the same key (one contaminated run, shown only as a hint): `gpt-oss-20b` chose the right tools
    but assumed values twice even with prompt v2; `qwen3.8-27b` hit the free tier's request-size limit on most
    tests and dropped the public event in test 4.
* **Rate limits.** The free tier limits requests per minute and per day, per key. The dispatcher reads every key in
  `.env` (`GROQ_API_KEY`, `GROQ_API_KEY_2`, ...) and alternates calls between them. On a per-minute limit it moves
  to the next key, or waits as long as Groq asks when there is only one. On a daily limit it stops using that key
  for that model. Only when every key's daily limit for gpt-oss-120b is used up does the **dashboard** switch to
  `gpt-oss-20b` (same family, separate quota), showing which model answered. The tests never switch models.

## 4. Dashboard (`streamlit run dashboard.py`)

A dark "control room" design: one surface, warm ink, one lime accent for controls. Data colours are the five
validated categorical hues for vans (colour-blind checked on the dark surface); rivals use the critical red with
a diamond shape and an "R" label, so no identity rests on colour alone. The group stamp is in the header and the
footer of every tab. Choose a day (0–99) and a configuration at the top; five headline numbers compare it with C0
on the same day.

| Tab | Shows |
|---|---|
| 01 Live map | an animated, step-by-step replay of the day: every van's trail, rivals, slips, drops and catches as they happen; play/pause (space), scrubber, a 10-slot timeline with disruption marks; per-slot weather, rush, events, tunnels, alerts and trip timing against the 240-unit slot; hover any cell for terrain and zone |
| 02 Schedule | vans × slots grid (trips with parcels, cost and timing bar; charging; broken-down van; tunnel-maintenance slots), deliveries per slot (on time / late), every parcel |
| 03 Risk | weather / rush / event zone / vehicle switches: P(delay) and multiplier per zone as a heat map and bars, plus the explaining-away example |
| 04 Rival | any Task 1 game replayed on the same animated map |
| 05 Dispatcher | the 10 test requests as one-click prompts; each answer shows the tool, the checked arguments, any block, the result and the reply |
| 06 Evidence | C0/C1/C2 means with 95% intervals, paired differences against zero, and the dispatcher scorecard |

The replay comes from frames recorded during the simulation (`run_day(record=True)`); recording does not change
any result. We checked every tab in a browser at 1024 and 1440 px wide with no exceptions, and sent a live request
through the LLM from the dashboard.

## 5. Limitations

* **Rescheduling approximation.** It treats a van that has not yet charged as having a full battery. A real
  scheduler would use the energy left.
* **One trip per slot** and lockstep movement simplify how real vans move.
* **Vans do not evade rivals** in the simulation. The Task 1 search is used in the game only.
* **The 10 days were all generated from our instance,** so the results speak for this city, not cities in general.
