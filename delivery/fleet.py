"""Task 2: fleet scheduling as a constraint satisfaction problem.

A day
-----
The instance fixes the counts (fleet, capacity, vehicle capabilities, special
classes, parcels per day, horizon, window width, charging bays). The parcels
themselves are generated here, seeded by the instance id, so the same CMS IDs
always give the same day. Each parcel has a destination cell, a class
(standard or one of our two special classes) and a time window of
`time_window_width_slots` consecutive slots.

In each slot a vehicle can make one trip: load at the depot, deliver that
slot's parcels, come back. A trip must fit in the trip budget, and a battery
charge lasts 2.5 budgets of driving. The budget is SLOT_BUDGET cost units, or the
round trip to the farthest cell if that is longer (dearer terrain at the viva), so
every parcel can be delivered in any slot. Every vehicle charges once a day at the
depot, which splits its day into two shifts.

Rescheduling after a disruption solves the same CSP over the parcels that are left
and the slots that are left. Each van then starts with the energy it has now, and
charging becomes optional: C_v is one of the remaining slots, or None (no charge).

Variables
---------
  X_p  for every parcel p: (vehicle, slot)                      -- the brief's variables
  C_v  for every vehicle v: the slot in which it charges at the depot

Constraints (table in docs/project_task2_fleet.md)
--------------------------------------------------
  (a) window      slot(X_p) inside p's time window                           unary
  (b) capability  class(p) in capabilities of vehicle(X_p)                   unary
  (c) capacity    at most `vehicle_capacity` parcels per (vehicle, slot)     n-ary, per trip
  (d) travel      optimal tour depot -> parcels -> depot <= SLOT_BUDGET,
                  costs from the OEL cost(a, b); and the trips before C_v
                  and after C_v each total <= BATTERY                        n-ary, per trip / vehicle
  (e) depot       vehicle v makes no trip in slot C_v, and at most
                  `charging_bays` vehicles charge in the same slot           binary / n-ary
  (f) tunnels     (our teleport-tunnel twist) the tunnels are shut for
                  maintenance in every TUNNEL_CLOSED_EVERY-th slot; a trip in
                  such a slot is costed *without* tunnels                    changes (d) per slot

The travel constraint uses the exact optimal tour (Held-Karp over at most
`vehicle_capacity` stops). Our costs are shortest-path costs, so they obey the
triangle inequality. Adding a parcel to a trip therefore never makes the
optimal tour cheaper: (c) and (d) are monotone, which forward checking relies on.
"""
import itertools
import random
import sys
import time
from dataclasses import dataclass, field, replace

import numpy as np

from delivery.api import Planner

SLOT_BUDGET = 200           # cost units per trip; the farthest reachable cell is a 188 round trip
BATTERY = 500               # cost units of driving per charge (calibrated in docs/project_task2_fleet.md)
                            # both grow together if a changed city has a farther cell: see trip_limits
TUNNEL_CLOSED_EVERY = 3     # tunnels shut in slots 0, 3, 6, 9
CLASS_SHARE = 0.15          # share of each special class among the parcels


# ------------------------------------------------------------------ the day

@dataclass
class Parcel:
    pid: int
    cell: tuple
    cls: str
    window: tuple            # (first slot, last slot), inclusive


@dataclass
class Day:
    parcels: list
    fleet: int
    capacity: int
    capabilities: list
    horizon: int
    bays: int
    depot: tuple
    budget: float
    battery: float
    tunnel_closed: set
    cost_open: object        # cost(a, b) with tunnels
    cost_closed: object      # cost(a, b) without tunnels
    label: str = ""

    def cost(self, slot):
        return self.cost_closed if slot in self.tunnel_closed else self.cost_open


def tunnel_closed_slots(horizon, every=TUNNEL_CLOSED_EVERY):
    return {t for t in range(horizon) if every and t % every == 0}


def make_planners(city):
    """OEL planners with and without the tunnels (constraint f)."""
    return Planner(city), Planner(replace(city, tunnels=[]))


def reachable_cells(city, planner):
    """Free cells a van can reach from the depot and come back from (4 cells sit in closed pockets)."""
    back = planner.dist_to(city.start)
    cm = planner.cost_map
    cells = [(r, c) for r in range(city.n) for c in range(city.n) if cm[r, c] != np.inf]
    return [p for p in cells if p != city.start and np.isfinite(back[p]) and np.isfinite(planner.cost(city.start, p))]


def trip_limits(city, planners):
    """(trip budget, battery) for this city: 200 and 500, scaled up together, in steps of 10
    budget units, if the farthest round trip (tunnels open or shut) needs more than 200."""
    far = max(p.cost(city.start, c) + p.cost(c, city.start) for p in planners
              for c in reachable_cells(city, planners[0]))
    budget = max(SLOT_BUDGET, 10 * int(np.ceil(far / 10)))
    return budget, budget * BATTERY / SLOT_BUDGET


def make_day(city, n_parcels=None, seed=0, budget=None, battery=None, planners=None, label=""):
    ext = city.project
    n_parcels = n_parcels or ext["parcels_per_day"]
    rng = np.random.default_rng([int(city.instance_id, 16), seed, n_parcels])
    p_open, p_closed = planners or make_planners(city)
    free = reachable_cells(city, p_open)
    if budget is None or battery is None:
        limits = trip_limits(city, (p_open, p_closed))
        budget, battery = budget or limits[0], battery or limits[1]
    horizon, width = ext["horizon_slots"], ext["time_window_width_slots"]
    classes = ext["special_parcel_classes"]
    parcels = []
    for pid in range(n_parcels):
        cell = free[rng.integers(len(free))]
        u = rng.random()
        cls = classes[0] if u < CLASS_SHARE else classes[1] if u < 2 * CLASS_SHARE else "standard"
        first = int(rng.integers(0, horizon - width + 1))
        parcels.append(Parcel(pid, cell, cls, (first, first + width - 1)))
    return Day(parcels=parcels, fleet=ext["fleet_size"], capacity=ext["vehicle_capacity"],
               capabilities=[set(c) for c in ext["vehicle_capabilities"]], horizon=horizon,
               bays=ext["charging_bays"], depot=city.start, budget=budget, battery=battery,
               tunnel_closed=tunnel_closed_slots(horizon), cost_open=p_open.cost,
               cost_closed=p_closed.cost, label=label)


# ------------------------------------------------------------------ the CSP

class FleetCSP:
    """Variables, domains and constraint checks, shared by both solvers."""

    def __init__(self, day, min_slot=0, blocked=frozenset(), start_energy=None):
        """min_slot: the first slot still open; blocked: (vehicle, slot) pairs that cannot
        be used (a broken vehicle, a closed depot). start_energy: battery left per vehicle
        when rescheduling mid-day; it also makes the charge optional (value None).
        Parcel ids must equal their index in day.parcels."""
        self.day = day
        self.P = len(day.parcels)
        self.V = day.fleet
        self.slots = list(range(day.horizon))
        self._tour = {}
        self.tour_evals = 0
        self.energy = dict(start_energy) if start_energy else {v: day.battery for v in range(self.V)}
        self.optional_charge = start_energy is not None
        # parcel domains after the unary constraints (a) window and (b) capability,
        # and dropping slots where the parcel could not be delivered even on its own
        self.parcel_dom = []
        for p in day.parcels:
            dom = [(v, t) for v in range(self.V) for t in range(max(p.window[0], min_slot), p.window[1] + 1)
                   if (v, t) not in blocked
                   and (p.cls == "standard" or p.cls in day.capabilities[v]) and self.trip_ok(t, (p.pid,))]
            self.parcel_dom.append(dom)
        none = [None] if self.optional_charge else []
        self.charge_dom = [none + [t for t in self.slots if t >= min_slot and (v, t) not in blocked]
                           for v in range(self.V)]

    # ---- one trip: (c) capacity, (d) slot budget, (f) tunnels
    def tour_cost(self, slot, pids):
        closed = slot in self.day.tunnel_closed
        key = (closed, frozenset(pids))
        hit = self._tour.get(key)
        if hit is not None:
            return hit
        self.tour_evals += 1
        cost, depot = self.day.cost(slot), self.day.depot
        cells = [self.day.parcels[i].cell for i in pids]
        k = len(cells)
        if k == 0:
            val = 0.0
        elif k > self.day.capacity:              # never a legal trip; a cheap lower bound is enough
            val = max(cost(depot, c) + cost(c, depot) for c in cells)
        else:
            # Held-Karp: best[(mask, j)] = cheapest depot -> every cell in mask, ending at j
            best = {(1 << j, j): cost(depot, cells[j]) for j in range(k)}
            for size in range(2, k + 1):
                for subset in itertools.combinations(range(k), size):
                    mask = sum(1 << j for j in subset)
                    for j in subset:
                        prev = mask & ~(1 << j)
                        best[(mask, j)] = min(best[(prev, i)] + cost(cells[i], cells[j])
                                              for i in subset if i != j)
            full = (1 << k) - 1
            val = min(best[(full, j)] + cost(cells[j], depot) for j in range(k))
        self._tour[key] = val
        return val

    def trip_ok(self, slot, pids):
        if len(pids) > self.day.capacity:
            return False
        cost, depot = self.day.cost(slot), self.day.depot
        for i in pids:                                    # quick lower bound before the exact tour
            c = self.day.parcels[i].cell
            if cost(depot, c) + cost(c, depot) > self.day.budget:
                return False
        return self.tour_cost(slot, pids) <= self.day.budget

    # ---- the battery part of (d), with the charging slot of (e)
    def split_ok(self, v, costs, c):
        """Can vehicle v charge in slot c (None: not at all), given its trip costs {slot: cost}?"""
        return costs.get(c, 0.0) == 0 and self.battery_excess(v, costs, c) == 0

    def battery_excess(self, v, costs, c):
        """How far the trips before and after charging slot c exceed the energy available
        (0 = fine): what the vehicle starts with, then one full battery. c None: no charge."""
        before = sum(x for t, x in costs.items() if c is None or t < c)
        after = sum(x for t, x in costs.items() if c is not None and t > c)
        return max(0.0, before - self.energy[v]) + max(0.0, after - self.day.battery)

    def vehicle_costs(self, trips, v, change=None):
        """{slot: tour cost} of vehicle v; `change` = (slot, pids) replaces one trip."""
        out = {}
        for t in self.slots:
            pids = trips.get((v, t))
            if change and change[0] == t:
                pids = change[1]
            if pids:
                out[t] = self.tour_cost(t, pids)
        return out

    # ---- independent full check of a finished schedule
    def violations(self, assign, charge):
        """Human-readable list of broken constraints (empty = valid)."""
        out, trips = [], {}
        for p in self.day.parcels:
            v, t = assign[p.pid]
            if not p.window[0] <= t <= p.window[1]:
                out.append(f"(a) parcel {p.pid} in slot {t}, window {p.window}")
            if p.cls != "standard" and p.cls not in self.day.capabilities[v]:
                out.append(f"(b) parcel {p.pid} ({p.cls}) on vehicle {v}")
            trips.setdefault((v, t), []).append(p.pid)
        for (v, t), pids in trips.items():
            if len(pids) > self.day.capacity:
                out.append(f"(c) vehicle {v} slot {t} carries {len(pids)}")
            elif self.tour_cost(t, pids) > self.day.budget:
                out.append(f"(d) vehicle {v} slot {t} tour {self.tour_cost(t, pids):.0f} > {self.day.budget}")
            if charge[v] == t:
                out.append(f"(e) vehicle {v} drives in its charging slot {t}")
        for v in range(self.V):
            costs, c = self.vehicle_costs(trips, v), charge.get(v)
            if c not in self.charge_dom[v]:
                out.append(f"(e) vehicle {v}: charging slot {c} is not available")
            elif self.battery_excess(v, costs, c) > 0:
                out.append(f"(d) vehicle {v} battery: the trips around charging slot {c} need more than it holds")
        for t in self.slots:
            n = sum(1 for v in range(self.V) if charge[v] == t)
            if n > self.day.bays:
                out.append(f"(e) {n} vehicles charging in slot {t}, {self.day.bays} bay(s)")
        return out

    def schedule_cost(self, assign):
        trips = {}
        for i, val in assign.items():
            trips.setdefault(val, []).append(i)
        return sum(self.tour_cost(t, pids) for (v, t), pids in trips.items())


# ------------------------------------------------------------------ solver 1: backtracking

@dataclass
class SolveResult:
    method: str
    solved: bool = False
    assignments: int = 0          # values tried (backtracking) / reassignments (min-conflicts)
    backtracks: int = 0
    runtime: float = 0.0
    tour_evals: int = 0
    assign: dict = field(default_factory=dict)
    charge: dict = field(default_factory=dict)
    outcome: str = ""
    history: list = field(default_factory=list)   # min-conflicts: conflicted variables per step


def backtracking(csp, mrv=True, forward_check=True, value_order=True, max_assignments=100_000):
    """Backtracking search over parcels ('p', i) and charging slots ('c', v).

    mrv:           pick the variable with the fewest legal values left (ties:
                   charging variables, then special-class parcels, then index).
    forward_check: after each assignment, delete the values of unassigned
                   variables that now break a constraint; back up at once if a
                   domain becomes empty.
    value_order:   try a parcel's values cheapest-first (the extra tour cost of
                   adding it to that trip), so parcels share trips.
    """
    t0 = time.perf_counter()
    name = "BT" + (" + MRV" if mrv else "") + (" + FC" if forward_check else "")
    res = SolveResult(name)
    day = csp.day
    domains = {("p", i): list(d) for i, d in enumerate(csp.parcel_dom)}
    domains.update({("c", v): list(d) for v, d in enumerate(csp.charge_dom)})
    static = sorted(domains, key=lambda x: (x[0] != "c", x[1]))   # plain BT: charging first, then parcels
    assign, charge, trips, charging = {}, {}, {}, {}
    special = {("p", p.pid) for p in day.parcels if p.cls != "standard"}

    def is_assigned(x):
        return x[1] in assign if x[0] == "p" else x[1] in charge

    def consistent(var, val):
        kind, i = var
        if kind == "p":
            v, t = val
            if charge.get(v) == t:
                return False
            members = trips.get((v, t), []) + [i]
            if not csp.trip_ok(t, members):
                return False
            options = [charge[v]] if v in charge else domains[("c", v)]
            costs = csp.vehicle_costs(trips, v, change=(t, members))
            return any(csp.split_ok(v, costs, c) for c in options)
        c = val
        if c is not None and charging.get(c, 0) >= day.bays:
            return False
        return csp.split_ok(i, csp.vehicle_costs(trips, i), c)

    def do(var, val):
        kind, i = var
        if kind == "p":
            assign[i] = val
            trips.setdefault(val, []).append(i)
        else:
            charge[i] = val
            charging[val] = charging.get(val, 0) + 1

    def undo(var, val):
        kind, i = var
        if kind == "p":
            del assign[i]
            trips[val].pop()
        else:
            del charge[i]
            charging[val] -= 1

    def forward(var, val):
        """Prune the values the new assignment touches: same vehicle (trip and
        battery), and the same charging slot (bays). Returns (removed, alive)."""
        kind, i = var
        v = val[0] if kind == "p" else i
        removed = []
        for other, dom in domains.items():
            if is_assigned(other):
                continue
            okind, j = other
            if okind == "p":
                touched = [w for w in dom if w[0] == v]
            elif j == v:
                touched = list(dom)
            elif kind == "c":
                touched = [w for w in dom if w == val]
            else:
                touched = []
            bad = [w for w in touched if not consistent(other, w)]
            if bad:
                for w in bad:
                    dom.remove(w)
                    removed.append((other, w))
                if not dom:
                    return removed, False
        return removed, True

    def select():
        free = [x for x in domains if not is_assigned(x)]
        if not free:
            return None
        if mrv:
            return min(free, key=lambda x: (len(domains[x]), x[0] != "c", x not in special, x[1]))
        return next(x for x in static if not is_assigned(x))

    def ordered(var):
        vals = list(domains[var])
        if value_order and var[0] == "p":
            i = var[1]

            def extra(val):
                old = trips.get(val, [])
                return csp.tour_cost(val[1], old + [i]) - csp.tour_cost(val[1], old) if len(old) < day.capacity else 1e9
            vals.sort(key=extra)
        return vals

    def solve():
        var = select()
        if var is None:
            return True
        for val in ordered(var):
            if res.assignments >= max_assignments:
                return False
            res.assignments += 1
            if not consistent(var, val):
                continue
            do(var, val)
            if forward_check:
                saved = domains[var]
                domains[var] = [val]
                removed, alive = forward(var, val)
                if alive and solve():
                    return True
                for other, w in removed:
                    domains[other].append(w)
                domains[var] = saved
            elif solve():
                return True
            undo(var, val)
            res.backtracks += 1
        return False

    sys.setrecursionlimit(max(10_000, sys.getrecursionlimit()))
    res.solved = solve()
    res.outcome = "solved" if res.solved else ("assignment limit" if res.assignments >= max_assignments
                                               else "no solution")
    res.assign, res.charge = dict(assign), dict(charge)
    res.runtime = time.perf_counter() - t0
    res.tour_evals = csp.tour_evals
    return res


# ------------------------------------------------------------------ solver 2: min-conflicts

def min_conflicts(csp, max_steps=20_000, seed=0, greedy_start=True, noise=0.05):
    """Local search over complete assignments.

    Start: charging slots spread over distinct slots, then every parcel (random
    order) takes its least-conflicting value given the parcels placed so far
    (greedy_start; False = uniformly random values). Unary constraints (a), (b)
    always hold because values come from the pruned domains.
    Step: pick a random conflicted variable and give it the value with the fewest
    conflicts (random tie-break); with probability `noise` take a random value
    instead, to walk off plateaus. Conflicts are updated incrementally: a move
    only changes the vehicles and charging slots it touches.

    Counting conflicts: (c), (d)-slot and (e) count 1 each. The battery part of
    (d) is graded instead: the extra battery overrun this value causes, divided
    by the battery size. A plain 0/1 count marks every parcel of an overloaded
    vehicle as equally bad, and moving one parcel rarely fixes the vehicle
    outright, so the search had no signal and never improved (docs explain).
    """
    t0 = time.perf_counter()
    rng = random.Random(seed)
    res = SolveResult("Min-conflicts")
    day = csp.day
    trips, charging, assign, charge = {}, {}, {}, {}
    if not all(csp.parcel_dom) or not all(csp.charge_dom):
        res.outcome = "no solution"                 # some variable has no legal value at all
        return res
    slots = list(csp.slots)
    rng.shuffle(slots)
    for v in range(csp.V):                          # spread the charges over the slots each van may use
        mine = [c for c in slots if c in csp.charge_dom[v]] or csp.charge_dom[v]
        charge[v] = next((c for c in mine if c not in charging), mine[0])
        charging[charge[v]] = charging.get(charge[v], 0) + 1

    E = day.battery

    def parcel_conf(i, val):
        """Conflicts if parcel i takes val (i is in no trip right now):
        whole constraints broken + extra battery overrun / E."""
        v, t = val
        members = trips.get(val, []) + [i]
        n = (charge[v] == t) + (not csp.trip_ok(t, members))
        with_i = csp.battery_excess(v, csp.vehicle_costs(trips, v, change=(t, members)), charge[v])
        without = csp.battery_excess(v, csp.vehicle_costs(trips, v), charge[v])
        return n + (with_i - without) / E

    def parcel_bad(i):
        """Is parcel i (in its trip) part of a broken constraint?"""
        v, t = assign[i]
        if charge[v] == t or not csp.trip_ok(t, trips[(v, t)]):
            return True
        return csp.battery_excess(v, csp.vehicle_costs(trips, v), charge[v]) > 0

    def charge_conf(v, c, own):
        n = 1 if trips.get((v, c)) else 0
        if c is not None:
            n += max(0, charging.get(c, 0) - own + 1 - day.bays)
        return n + csp.battery_excess(v, csp.vehicle_costs(trips, v), c) / E

    order = list(range(csp.P))
    rng.shuffle(order)
    for i in order:
        dom = csp.parcel_dom[i]
        val = min(dom, key=lambda w: (parcel_conf(i, w), rng.random())) if greedy_start else rng.choice(dom)
        assign[i] = val
        trips.setdefault(val, []).append(i)

    by_vehicle = {}
    for i, (v, t) in assign.items():
        by_vehicle.setdefault(v, set()).add(i)
    conf = {("p", i) for i in assign if parcel_bad(i)}
    conf |= {("c", v) for v in charge if charge_conf(v, charge[v], 1)}

    def refresh(vehicles, cslots):
        for v in vehicles:
            for i in by_vehicle.get(v, ()):
                (conf.add if parcel_bad(i) else conf.discard)(("p", i))
        for v in range(csp.V):
            if v in vehicles or (charge[v] is not None and charge[v] in cslots):
                (conf.add if charge_conf(v, charge[v], 1) else conf.discard)(("c", v))

    for _ in range(max_steps):
        res.history.append(len(conf))
        if not conf:
            res.solved = True
            break
        kind, i = rng.choice(sorted(conf))
        if kind == "p":
            old = assign[i]
            trips[old].remove(i)
            by_vehicle[old[0]].discard(i)
            dom = csp.parcel_dom[i]
            if rng.random() < noise:
                new = rng.choice(dom)
            else:
                _, _, new = min((parcel_conf(i, w), rng.random(), w) for w in dom)
            assign[i] = new
            trips.setdefault(new, []).append(i)
            by_vehicle.setdefault(new[0], set()).add(i)
            refresh({old[0], new[0]}, set())
        else:
            old = charge[i]
            charging[old] -= 1
            if rng.random() < noise:
                new = rng.choice(csp.charge_dom[i])
            else:
                _, _, new = min((charge_conf(i, c, 0), rng.random(), c) for c in csp.charge_dom[i])
            charge[i] = new
            charging[new] = charging.get(new, 0) + 1
            refresh({i}, {old, new})
        res.assignments += 1
    res.outcome = "solved" if res.solved else "step limit"
    res.assign, res.charge = dict(assign), dict(charge)
    res.runtime = time.perf_counter() - t0
    res.tour_evals = csp.tour_evals
    return res
