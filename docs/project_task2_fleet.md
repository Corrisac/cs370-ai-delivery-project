# Project Task 2: Fleet Scheduling (draft for the report)

Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)

Code: `delivery/fleet.py` (day generator, CSP, backtracking, min-conflicts) and `delivery/task2.py` (experiments).
Reproduce: `python run_all.py task2` (about 5 minutes). Outputs: `results/project/T2_*`.

## 1. The instance

From `oel_instance.py --project`:
* Fleet: 5 vehicles, capacity 7 each. V2 can carry cold-chain, V3 hazmat, V4 both, V0 and V1 standard only.
* Parcels: 53 per day, 128 in the stress test.
* Time: 10 slots, time windows 3 slots wide.
* Depot: 1 charging bay.

The instance gives only these counts, not the parcels. We generate each parcel from a seed made of the instance id,
the day number and the parcel count, so the same CMS IDs always give the same days. A parcel gets:
* a random reachable cell (4 free cells sit in closed pockets and are never used);
* a class: 15% hazmat, 15% cold-chain, the rest standard;
* a random 3-slot window inside the 10 slots.

Our own settings:

| Setting | Value | Why |
|---|---|---|
| Trip budget (one slot of driving) | 200 cost units | the farthest reachable cell is a 188 round trip from the depot, so any single parcel fits in any slot |
| Battery per charge | 500 cost units | calibrated (section 5): at 450 or below neither solver finds the stress schedule; at 600 even greedy backtracking does, so nothing is learned |
| Tunnel maintenance | slots 0, 3, 6, 9 | constraint (f) |

## 2. CSP model

**Variables.**
* X_p, one per parcel: (vehicle, slot). This is one variable whose values are pairs, as in the brief: "the vehicle and the time slot of each parcel".
* C_v, one per vehicle: the slot in which it charges at the depot.
* 53 + 5 = 58 variables for the daily day, 133 for the stress test.

**Domains.** X_p: vehicle in 0..4, slot in 0..9 (50 values), cut down by the unary constraints before search.
C_v: slots 0..9.

If a change at the viva makes some cell more expensive to reach (for example mud 9), the trip budget grows in steps of
10 to the farthest round trip and the battery grows with it, so every parcel can still be delivered in any slot.

**Rescheduling (Task 4)** uses the same CSP on the parcels and slots that are left. Each van then starts with the energy
it has, and C_v may also be "no charge".

**One trip per slot.** In a slot, a vehicle loads at the depot, delivers that slot's parcels in the cheapest order,
and comes back.

| # | Constraint | Scope | Formal rule |
|---|---|---|---|
| (a) | Time window | unary on X_p | slot(X_p) ∈ [e_p, l_p] |
| (b) | Capability | unary on X_p | class(p) = standard or class(p) ∈ caps(vehicle(X_p)) |
| (c) | Capacity | n-ary: all parcels of one trip | \|{p : X_p = (v, t)}\| ≤ 7 |
| (d) | Travel time | n-ary: one trip, and one vehicle's day | tour(v, t) ≤ 200, where tour = optimal depot → parcels → depot tour with the OEL `cost(a, b)`. Battery: Σ tour(v, t) over t < C_v ≤ 500 and over t > C_v ≤ 500 |
| (e) | Depot | binary X_p–C_v; n-ary over the C_v | no trip of v in slot C_v; at most 1 (charging bays) vehicle with C_v = t |
| (f) | Tunnel maintenance (our teleport-tunnel twist) | modifies (d) | in slots 0, 3, 6, 9 the tunnels are shut, so tour(v, t) is costed on the city without tunnels |

**How (d) is checked.** A trip has at most 7 stops, so we compute its optimal tour exactly with Held-Karp
(2^7·7² steps), cached per set of parcels. Every cost comes from the OEL planner's `cost(a, b)`. These are
shortest-path costs, so they obey the triangle inequality, and adding a parcel can never make a trip cheaper.
Constraints (c) and (d) are therefore *monotone*: once a partial trip breaks them, any larger trip does too.
Forward checking relies on this to be sound.

**Rule (f) has a real effect.** Of the cells reachable from the depot:
* 17 need more than 150 for a round trip with the tunnels open, and 27 with them shut;
* with the tunnels shut, the median round trip rises from 90 to 94.

So trips in maintenance slots must be shorter, and the solver has to move far parcels into open slots.

## 3. Solvers (both from scratch, `delivery/fleet.py`)

**Backtracking with MRV and forward checking.**
* MRV picks the unassigned variable with the fewest values left. Ties go to charging variables first, then
  hazmat/cold-chain parcels, which have fewer vehicles, then the lowest index.
* Values are tried cheapest first: the extra tour cost of adding the parcel to that trip. This makes parcels share trips.
* After each assignment, forward checking re-tests the values it could have broken:
  * values on the same vehicle (trip and battery);
  * the same vehicle's charging slot;
  * other vehicles' charging values in the same slot (bays).
* If a domain becomes empty, the search backs up at once.

For the ablation, MRV, forward checking and value ordering can each be switched off.

**Min-conflicts.** Local search over complete assignments.
* **Start:** charging slots go to distinct random slots. Then each parcel, in random order, takes its
  least-conflicting value given the parcels already placed (greedy start, as in Minton et al.).
* **Step:** pick a random conflicted variable and give it the value with the fewest conflicts, breaking ties at
  random. With probability 0.05 it takes a random value instead, to walk off plateaus.
* **Incremental:** a move only rechecks the vehicles and charging slots it touched.

**A lesson from building it.** The first version counted each broken constraint as 1. Every parcel on a vehicle
whose battery was over its limit then looked equally bad, and moving one parcel almost never fixed the whole vehicle.
The search got no signal and never improved: 133 conflicted variables at step 0 and still 133 at step 5,000.
Counting the battery part as the *extra overrun / battery size* (a graded violation) fixed it.

**Checking.** Every schedule a solver returns as solved is re-checked by `FleetCSP.violations`, an independent
check of all six constraints. The run stops if any schedule fails. All 61 solved schedules passed.

## 4. Results (`T2_results`, 10 days of each size, mean ± 95% CI)

"Assignments" = values tried for backtracking (including those the consistency check rejects), and reassignments for
min-conflicts. Backtracking gives up after 20,000 assignments, min-conflicts after 20,000 steps.

| Instance | Method | Solved | Assignments | Run time (s) | Trips | Total route cost |
|---|---|---|---|---|---|---|
| daily (53) | BT, plain | 10/10 | 250 ± 12 | 0.009 | 23.7 | 3,189 ± 135 |
| daily (53) | BT + MRV | 10/10 | 112 ± 13 | 0.031 | 15.2 | 2,374 ± 221 |
| daily (53) | BT + FC | 10/10 | 58 ± 0 | 0.036 | 16.6 | 2,543 ± 223 |
| daily (53) | **BT + MRV + FC** | 10/10 | **58 ± 0** | 0.048 | **14.5** | **2,284 ± 139** |
| daily (53) | Min-conflicts | 10/10 | 18 ± 16 | 0.018 | 25.5 | 3,328 ± 114 |
| stress (128) | BT, plain | 0/10 | 20,000 (limit) | 0.26 | – | – |
| stress (128) | BT + MRV | 0/10 | 20,000 (limit) | 0.23 | – | – |
| stress (128) | BT + FC | 0/10 | 20,000 (limit) | 15.6 ± 7.2 | – | – |
| stress (128) | BT + MRV + FC | 1/10 | 18,531 ± 3,323 | 11.1 ± 3.5 | 24 | 3,982 |
| stress (128) | **Min-conflicts** | **10/10** | **2,972 ± 3,183** | **4.4 ± 4.3** | 30.1 | 4,599 ± 81 |

Figures:
* `T2_schedule_daily.png`: day 0 schedule from BT + MRV + FC. Shaded columns are tunnel-maintenance slots, and
  each cell shows parcels and tour cost.
* `T2_schedule_stress.png`: stress day 0 from min-conflicts.
* `T2_min_conflicts.png`: conflicted variables per step on day 0.

## 5. When each method works better

* **Daily instance: backtracking with MRV and forward checking.** Forward checking never needs to back up here:
  58 assignments for 58 variables, 0 backtracks on all 10 days. It removes every doomed value before it is tried.
  Plain backtracking tries 4× more values, though it also never backtracks: the extra values fail the consistency
  check at once.
* **Backtracking also gives better schedules.** It packs parcels into 14.5 trips (2,284 cost) against
  min-conflicts' 25.5 trips (3,328). Value ordering puts each parcel where it adds the least tour cost, while
  min-conflicts stops at the first schedule with no conflicts, however many trips it uses.
* **Stress instance: min-conflicts.** It solved all 10 days in 4.4 s on average (one day took 15,458 steps; the
  others under 3,000). Backtracking solved 1 of 10 within 20,000 assignments.
  * With 128 parcels and a tight battery, an early choice can doom the search many levels down: a charging slot,
    or which vehicle takes a far parcel.
  * Forward checking only looks one step ahead, so backtracking spends its budget re-ordering the bottom of a
    hopeless subtree.
  * Min-conflicts repairs any variable at any time, so a bad early choice costs it one step, not a subtree.
* **Forward checking is the expensive part on the stress test.** BT + FC took 16 s to reach its limit, against
  0.3 s for plain BT, because each assignment re-tests many values with exact tours. It still failed.
* **Choosing the battery size shows the trade-off.** At 600, greedy backtracking finds the stress schedule without
  backtracking; at 450 neither method finds one (probably none exists). The interesting band, where local search
  wins, is narrow.

## 6. Limitations

* Our day model (one round trip per slot) is a simplification; real vans chain deliveries across slots.
* Backtracking with a 20,000 limit cannot prove that a stress day has no schedule. Min-conflicts found one on every
  day, so they all have one.
* Min-conflicts is not optimising cost. A second phase (for example simulated annealing on route cost, keeping
  feasibility) would close the 45% cost gap to backtracking.
