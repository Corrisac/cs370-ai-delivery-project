"""Task 4: the control tower. One simulated day, three configurations.

Each simulated day
------------------
1. Schedule. C0: greedy (OEL planner only, no CSP). C1 and C2: the Task 2 CSP
   (backtracking with MRV + FC, min-conflicts if that fails).
2. Each slot, every van with parcels drives its trip, cell by cell, in lockstep
   with the other vans and the rivals:
   * order of stops: exact cheapest tour (Held-Karp) on the planner's costs;
     path between stops: the OEL planner (C0/C1 plain costs, C2 risk-aware
     costs from the Task 3 network for this slot's weather/rush/events);
   * slips (Task 1): with probability 0.27 a move goes to another neighbour,
     and the van replans from there;
   * travel time: each cell entered takes cost x the world's travel multiplier
     for that cell and slot (the hidden Task 3 mechanism, never seen by the van);
   * rivals: interceptors at half speed (Task 1) head for the nearest van; a
     caught van is held INTERCEPT_DELAY time units, and the rival goes back to
     a far den and rests RIVAL_REST steps. Rivals cannot enter the depot yard
     or a delivery stop;
   * tunnels shut in maintenance slots (Task 2, constraint f).
3. Battery: a van starts a trip only if it has the energy for the planned route;
   otherwise it stays (and may charge) and its parcels move to its next slots that
   still have room, never more than the capacity per trip. Slips can still drain a
   battery on the road: the van then waits SWAP_DELAY for a battery swap. Idle vans
   charge when a bay is free.
4. Every disruption triggers a reschedule of all undelivered parcels. Our instance has
   slot 2 rival_swarm (3 extra rivals in the centre for SWARM_SLOTS slots),
   slot 4 vehicle_breakdown (van 1 out for the rest of the day),
   slot 7 rush_parcel (6 new parcels due by the end of the day).
   The generator's two other kinds also work, in case one is set at the viva:
   depot_outage (no trip or charge starts for `target` slots) and road_closure (the
   road out of the depot in direction `target`, 0-3 = N, S, W, E, is closed to normal
   traffic for the rest of the day: its cells cost CLOSURE_FACTOR times as much).

A parcel is on time if it is delivered no later than the end of its window.
A trip that runs over the slot spills into the next slot (and delays that van's
next trip). A slot lasts SLOT_TIME = 1.2 x the trip budget.

Common random numbers: on the same day every configuration faces the same weather,
events, cell delays and rival dens, and the n-th move of van v in slot t draws the
same slip number, whatever the other vans or the schedule do.
"""
import itertools
from dataclasses import dataclass, field, replace

import numpy as np

from delivery.api import Planner
from delivery.fleet import (FleetCSP, Parcel, backtracking, make_day, make_planners,
                            min_conflicts, reachable_cells)
from delivery.problem import MOVES
from delivery.rival import RivalGame
from delivery.risk import P_EVENT, P_WEATHER, P_WORN, STATES, world_travel, zone_grid, zone_of

SLOT_SLACK = 1.2           # one slot lasts 1.2 x the trip budget (240 time units for 200)
RUSH_SLOTS = {1, 7, 8}     # morning and evening rush: 3 slots of 10, as P(rush) = 0.30 in Task 3
INTERCEPT_DELAY = 30       # time a caught van is held
RIVAL_REST = 20            # steps a rival waits at its den after a catch
EVENT_SLOTS = 3            # a public event lasts 3 slots
SWARM_SLOTS = 2            # a rival swarm stays 2 slots
SWAP_DELAY = 60            # time a van with an empty battery waits for a roadside swap
CLOSURE_FACTOR = 5         # cost multiplier of a closed road
CLOSURE_CELLS = range(2, 6)     # the closed stretch: 2 to 5 cells from the depot
CONFIGS = ("C0", "C1", "C2")


# ------------------------------------------------------------------ the world of one day

@dataclass
class World:
    weather: list          # index per slot
    rush: list             # bool per slot
    events: list           # per slot: {zone: bool}
    worn: list             # bool per vehicle
    travel: list           # per slot: n x n travel multiplier (without the worn-van part)
    rival_dens: list       # where the day's base rival starts each slot
    swarm_dens: list       # where swarm rivals start
    slip_seed: int

    def slips(self, t, v):
        """The slip draws of van v in slot t: its own stream, so they do not depend on
        what any other van does or on the configuration."""
        return np.random.default_rng([self.slip_seed, t, v])


def make_world(city, day_seed, fleet):
    rng = np.random.default_rng([int(city.instance_id, 16), 4, day_seed])
    horizon = city.project["horizon_slots"]
    weather = [int(rng.choice(3, p=P_WEATHER))]
    for _ in range(1, horizon):                       # weather tends to persist
        weather.append(weather[-1] if rng.random() < 0.7 else int(rng.choice(3, p=P_WEATHER)))
    rush = [t in RUSH_SLOTS for t in range(horizon)]
    events = [{z: False for z in STATES["zone"]} for _ in range(horizon)]
    # Events come as 3-slot blocks. The block probability is set so that each slot has an
    # event with probability P_EVENT[z], the value the Task 3 network was trained on.
    for z in STATES["zone"]:
        if rng.random() < P_EVENT[z] * horizon / EVENT_SLOTS:
            start = int(rng.integers(0, horizon - EVENT_SLOTS + 1))
            for t in range(start, start + EVENT_SLOTS):
                events[t][z] = True
    worn = [bool(rng.random() < P_WORN) for _ in range(fleet)]
    zones = zone_grid(city)
    flat = zones.ravel()
    travel = []
    for t in range(horizon):
        ev = np.array([events[t][z] for z in flat])
        _, mult = world_travel(rng, flat, np.full(len(flat), weather[t]), np.full(len(flat), rush[t]),
                               ev, np.zeros(len(flat), dtype=bool))
        travel.append(mult.reshape(zones.shape))
    game = RivalGame(city)
    far = [p for p in game.rival_cells if game.rsteps[p].get(city.start, 99) >= 8]
    centre = [p for p in game.rival_cells if zones[p] == "centre" and p != city.start
              and game.rsteps[p].get(city.start, 99) >= 3]
    dens = [far[i] for i in rng.integers(len(far), size=horizon)]
    swarm = [centre[i] for i in rng.integers(len(centre), size=20)]
    return World(weather, rush, events, worn, travel, dens, swarm, int(rng.integers(1 << 30)))


def slot_evidence(world, t, swarm_zones=()):
    """What the control tower observes at the start of slot t (for C2's risk map)."""
    ev = {"weather": STATES["weather"][world.weather[t]], "rush_hour": "yes" if world.rush[t] else "no"}
    zone_ev = {z: {"public_event": "yes" if world.events[t][z] else "no"} for z in STATES["zone"]}
    for z in swarm_zones:                             # rivals jamming a zone look like heavy traffic
        zone_ev[z] = {"congestion": "high"}
    return ev, zone_ev


# ------------------------------------------------------------------ scheduling

def greedy_schedule(day, parcels, start_slot=0, blocked=frozenset(), load=None):
    """C0: no CSP. Each parcel (earliest window first) goes to the first slot from
    its window start with a capable van that still has room. No travel-time,
    battery or charging reasoning; parcels that do not fit go late."""
    load = dict(load or {})
    out = {}
    for p in sorted(parcels, key=lambda p: (p.window[0], p.pid)):
        placed = False
        for t in range(max(p.window[0], start_slot), day.horizon):
            vans = [v for v in range(day.fleet) if (v, t) not in blocked
                    and (p.cls == "standard" or p.cls in day.capabilities[v])
                    and load.get((v, t), 0) < day.capacity]
            if vans:
                v = min(vans, key=lambda v: (load.get((v, t), 0), v))
                out[p.pid] = (v, t)
                load[(v, t)] = load.get((v, t), 0) + 1
                placed = True
                break
        if not placed:
            out[p.pid] = None                          # nobody can take it today
    return out


def csp_schedule(day, min_slot=0, blocked=frozenset(), start_energy=None, seed=0):
    """C1/C2: backtracking with MRV + FC; if it gives up, min-conflicts; if that
    also fails, min-conflicts' best effort (some rules broken: noted in the log).
    Returns (assignment, charging slots, method, broken rules)."""
    csp = FleetCSP(day, min_slot, blocked, start_energy)
    if any(not d for d in csp.parcel_dom):            # some parcel can no longer be placed at all
        empty = [i for i, d in enumerate(csp.parcel_dom) if not d]
        for i in empty:                               # let it go late: any capable van, any open slot
            p = day.parcels[i] = replace(day.parcels[i], window=(min_slot, day.horizon - 1))
            csp.parcel_dom[i] = [(v, t) for v in range(day.fleet) for t in range(min_slot, day.horizon)
                                 if (v, t) not in blocked and (p.cls == "standard" or p.cls in day.capabilities[v])]
        lost = [i for i in empty if not csp.parcel_dom[i]]
        if lost:                                      # nobody can carry it any more today: schedule the others
            keep = [i for i in range(len(day.parcels)) if i not in lost]
            sub = replace(day, parcels=[replace(day.parcels[i], pid=k) for k, i in enumerate(keep)])
            got, charge, method, broken = csp_schedule(sub, min_slot, blocked, start_energy, seed)
            return {**{keep[k]: val for k, val in got.items()}, **{i: None for i in lost}}, charge, method, broken
    res = backtracking(csp, max_assignments=5_000)
    method = "BT+MRV+FC"
    if not res.solved:
        res = min_conflicts(csp, max_steps=5_000, seed=seed)
        method = "min-conflicts" if res.solved else "min-conflicts (best effort)"
    return res.assign, res.charge, method, csp.violations(res.assign, res.charge)


# ------------------------------------------------------------------ helpers

def tour_order(cost, depot, cells):
    """Cheapest order to visit `cells` from the depot and return (Held-Karp)."""
    k = len(cells)
    if k <= 1:
        return list(range(k))
    best = {(1 << j, j): (cost(depot, cells[j]), None) for j in range(k)}
    for size in range(2, k + 1):
        for subset in itertools.combinations(range(k), size):
            mask = sum(1 << j for j in subset)
            for j in subset:
                prev = mask & ~(1 << j)
                best[(mask, j)] = min((best[(prev, i)][0] + cost(cells[i], cells[j]), i)
                                      for i in subset if i != j)
    full = (1 << k) - 1
    j = min(range(k), key=lambda j: best[(full, j)][0] + cost(cells[j], depot))
    order, mask = [], full
    while j is not None:
        order.append(j)
        mask, j = mask & ~(1 << j), best[(mask, j)][1]
    return order[::-1]


@dataclass
class Van:
    vid: int
    energy: float
    carry: float = 0.0           # time already used of this slot (overrun from the last trip)
    broken: bool = False


@dataclass
class DayLog:
    config: str
    day: int
    parcels: int = 0
    on_time: int = 0
    late: int = 0
    undelivered: int = 0
    route_cost: float = 0.0
    interceptions: int = 0
    delay_time: float = 0.0         # time lost to slow cells (travel time - cost, without interceptions)
    slips: int = 0
    reschedules: int = 0
    schedule_methods: list = field(default_factory=list)
    battery_waits: int = 0          # planned trips that had to wait for a charge
    battery_swaps: int = 0          # batteries that ran empty on the road
    slot_time: float = 0.0
    disruptions: list = field(default_factory=list)      # the scripted disruptions of this day
    charges: list = field(default_factory=list)          # (van, slot) of every charge taken
    trips: list = field(default_factory=list)            # per trip: dict (for the dashboard)
    deliveries: dict = field(default_factory=dict)       # pid -> (slot delivered, on time)
    rival_tracks: list = field(default_factory=list)     # per slot: list of rival paths
    events: list = field(default_factory=list)           # text lines
    frames: list = field(default_factory=list)           # per slot (record only): step-by-step replay

    @property
    def on_time_rate(self):
        return self.on_time / self.parcels if self.parcels else float("nan")


# ------------------------------------------------------------------ the simulation

class ControlTower:
    """Holds what does not change between days: planners, rival tables, the risk network."""

    def __init__(self, city, risk_model=None):
        self.city = city
        self.ext = city.project
        self.planners = make_planners(city)                       # plain: tunnels open / shut
        self.game = RivalGame(city)
        self.cells = reachable_cells(city, self.planners[0])
        self.risk = risk_model
        if self.risk is None:
            from delivery.risk import RiskModel
            self.risk = RiskModel(city)
        self._cache = {}

    def closed_road(self, direction):
        """The free cells of the road leaving the depot in direction 0-3 (N, S, W, E)."""
        (r, c), (dr, dc) = self.city.start, list(MOVES.values())[direction % 4]
        return [(r + k * dr, c + k * dc) for k in CLOSURE_CELLS if self.city.is_free(r + k * dr, c + k * dc)]

    def plain_planner(self, tunnels_shut, closure=None):
        """The OEL planner on plain costs, with the tunnels shut and / or a road closed."""
        if closure is None:
            return self.planners[1 if tunnels_shut else 0]
        key = ("plain", tunnels_shut, closure)
        if key not in self._cache:
            base = self.planners[1 if tunnels_shut else 0]
            self._cache[key] = Planner(base.city, cost_map=self.close_road(base.cost_map, closure))
        return self._cache[key]

    def close_road(self, cost_map, closure):
        cm = cost_map.copy()
        for cell in self.closed_road(closure):
            cm[cell] *= CLOSURE_FACTOR
        return cm

    # ---- planners per configuration and slot
    def planner(self, config, day, t, world, swarm_zones=(), closure=None):
        closed = t in day.tunnel_closed
        if config != "C2":
            return self.plain_planner(closed, closure)
        ev, zone_ev = slot_evidence(world, t, swarm_zones)
        key = (closed, closure, tuple(sorted(ev.items())), tuple(sorted((z, tuple(sorted(e.items()))) for z, e in zone_ev.items())))
        if key not in self._cache:
            cm, _ = self.risk.risk_cost_map(ev, zone_ev)
            if closure is not None:
                cm = self.close_road(cm, closure)
            city = replace(self.city, tunnels=[]) if closed else self.city
            self._cache[key] = Planner(city, cost_map=cm)
        return self._cache[key]

    def rush_parcels(self, day, n, slot, day_seed):
        """n new standard parcels at random cells, due by the end of the day."""
        rng = np.random.default_rng([int(self.city.instance_id, 16), 7, day_seed])
        return [Parcel(len(day.parcels) + k, self.cells[rng.integers(len(self.cells))], "standard",
                       (slot, day.horizon - 1)) for k in range(n)]

    @staticmethod
    def _postpone(assign, delivered, v, t, pids, day, blocked):
        """Move parcels that could not leave in slot t to van v's next slots, filling each
        only up to the capacity. A parcel with no room left today stays undelivered."""
        for i in pids:
            assign[i] = None
            for s in range(t + 1, day.horizon):
                load = sum(1 for q, w in assign.items() if w == (v, s) and q not in delivered)
                if (v, s) not in blocked and load < day.capacity:
                    assign[i] = (v, s)
                    break

    # ---- one day
    def run_day(self, config, day_seed, record=False, disrupted=True):
        """Simulate one day. disrupted=False leaves out the instance's scripted disruptions:
        the "normal day" of the demo. All reported results use disrupted days."""
        city, ext = self.city, self.ext
        day = make_day(city, seed=day_seed, planners=self.planners, label=f"day {day_seed}")
        world = make_world(city, day_seed, day.fleet)
        slot_time = SLOT_SLACK * day.budget
        log = DayLog(config, day_seed, parcels=len(day.parcels), slot_time=slot_time)
        vans = [Van(v, energy=day.battery) for v in range(day.fleet)]
        delivered = {}                                            # pid -> slot actually delivered
        blocked = set()
        outage = set()                                            # slots in which the depot is shut
        swarm, swarm_until, closure = 0, -1, None

        def plan(min_slot, note):
            """Schedule every parcel not yet delivered, from slot min_slot on."""
            todo = [p for p in day.parcels if p.pid not in delivered]
            if config == "C0":
                new = greedy_schedule(day, todo, min_slot, frozenset(blocked))
                charge, method = {}, "greedy"
            else:
                # a sub-problem over the remaining parcels only (re-numbered 0..k-1). In a
                # reschedule every van starts with the energy it has now and may book one charge.
                sub = replace(day, parcels=[replace(p, pid=k) for k, p in enumerate(todo)])
                energy = {v.vid: v.energy for v in vans} if min_slot else None
                got, charge, method, _ = csp_schedule(sub, min_slot, frozenset(blocked), energy, seed=day_seed)
                new = {todo[k].pid: val for k, val in got.items()}
            log.schedule_methods.append(f"{note}: {method}")
            out = {pid: val for pid, val in assign.items() if pid in delivered}
            out.update(new)
            return out, charge

        assign = {}
        day.original_windows = {p.pid: p.window for p in day.parcels}
        assign, charge = plan(0, "start of day")
        disruptions = {}
        for d in ext["disruptions"] if disrupted else []:
            disruptions.setdefault(d["slot"], []).append(d)
        log.disruptions = [d for ds in disruptions.values() for d in ds]

        for t in range(day.horizon):
            # ---------------- disruptions at the start of the slot
            today = disruptions.get(t, [])
            for d in today:
                if d["type"] == "vehicle_breakdown":
                    vans[d["target"]].broken = True
                    blocked |= {(d["target"], s) for s in range(t, day.horizon)}
                    log.events.append(f"slot {t}: van {d['target']} breaks down")
                elif d["type"] == "rush_parcel":
                    new = self.rush_parcels(day, d["target"], t, day_seed)
                    day.parcels += new
                    day.original_windows.update({p.pid: p.window for p in new})
                    log.parcels = len(day.parcels)
                    log.events.append(f"slot {t}: {d['target']} rush parcels arrive")
                elif d["type"] == "rival_swarm":
                    swarm, swarm_until = d["target"], t + SWARM_SLOTS - 1
                    log.events.append(f"slot {t}: rival swarm ({d['target']} rivals) in the centre")
                elif d["type"] == "depot_outage":
                    outage |= set(range(t, min(t + d["target"], day.horizon)))
                    blocked |= {(v, s) for v in range(day.fleet) for s in outage}
                    log.events.append(f"slot {t}: depot shut for {d['target']} slot(s)")
                elif d["type"] == "road_closure":
                    closure = d["target"]
                    day.cost_open = self.plain_planner(False, closure).cost
                    day.cost_closed = self.plain_planner(True, closure).cost
                    log.events.append(f"slot {t}: road {'NSWE'[closure % 4]} of the depot closed")
            if today:                                          # reschedule everything not yet delivered
                for p in day.parcels:                          # missed windows: still deliver, late
                    if p.pid not in delivered and p.window[1] < t:
                        day.parcels[p.pid] = replace(p, window=(t, day.horizon - 1))
                assign, charge = plan(t, f"slot {t} {' + '.join(d['type'] for d in today)}")
                log.reschedules += 1
            swarm_zones = ("centre",) if t <= swarm_until else ()

            # ---------------- trips this slot
            trips = {}
            for pid, val in assign.items():
                if val is not None and val[1] == t and pid not in delivered:
                    trips.setdefault(val[0], []).append(pid)
            planner = self.planner(config, day, t, world, swarm_zones, closure)
            plain = self.plain_planner(t in day.tunnel_closed, closure)
            active = {}
            for v, pids in trips.items():
                van = vans[v]
                if van.broken or t in outage:
                    self._postpone(assign, delivered, v, t, pids, day, blocked)
                    continue
                cells = [day.parcels[i].cell for i in pids]
                order = tour_order(planner.cost, day.depot, cells)
                need = sum(plain.cost(a, b) for a, b in zip([day.depot] + [cells[i] for i in order],
                                                             [cells[i] for i in order] + [day.depot]))
                if need > van.energy:                          # not enough charge: wait for one
                    log.battery_waits += 1
                    self._postpone(assign, delivered, v, t, pids, day, blocked)
                    continue
                active[v] = dict(targets=[cells[i] for i in order] + [day.depot],
                                 pids=[pids[i] for i in order], pos=day.depot,
                                 time=van.carry, path=[day.depot], cost=0.0, rng=world.slips(t, v))
            # idle vans charge (one bay, emptiest battery first); the CSP's charging slot is honoured
            idle = [v for v in range(day.fleet) if v not in active and not vans[v].broken]
            bays = 0 if t in outage else day.bays
            for v in sorted(idle, key=lambda v: (charge.get(v) != t, vans[v].energy)):
                at_depot = vans[v].carry < slot_time           # not still out on a long trip
                if bays and at_depot and vans[v].energy < day.battery:
                    vans[v].energy = day.battery
                    log.charges.append((v, t))
                    bays -= 1
                vans[v].carry = max(0.0, vans[v].carry - slot_time)

            rivals = [world.rival_dens[t]] + (world.swarm_dens[:swarm] if swarm_zones else [])
            homes = [world.rival_dens[(t + k) % len(world.rival_dens)] for k in range(len(rivals))]
            rest = [0] * len(rivals)
            tracks = [[r] for r in rivals]
            step = 0
            frames, marks = [], []                             # replay for the dashboard (record only)

            def snap():
                if record:
                    frames.append(dict(vans={v: a["pos"] for v, a in active.items()}, rivals=list(rivals)))

            def contact():
                """Interceptions: a rival on the same cell as a van that is still delivering. Checked
                after the vans move and again after the rivals move, so the two cannot swap places."""
                for v, a in active.items():
                    if not a["targets"]:
                        continue
                    for k, r in enumerate(rivals):
                        if r == a["pos"]:
                            a["time"] += INTERCEPT_DELAY
                            log.interceptions += 1
                            if record:
                                marks.append(dict(step=step, kind="catch", cell=r, van=v))
                            rivals[k] = homes[k]               # the rival is sent back to its den
                            rest[k] = RIVAL_REST
                            tracks[k].append(rivals[k])
            snap()
            while any(a["targets"] for a in active.values()):
                step += 1
                for v, a in active.items():
                    while a["targets"] and a["targets"][0] == a["pos"]:   # reached early (e.g. by a slip)
                        a["targets"].pop(0)
                    if not a["targets"]:
                        continue
                    target = a["targets"][0]
                    path = planner.path(a["pos"], target)
                    nxt = path[1]
                    u, pick = a["rng"].random(2)               # two draws per move, slip or not
                    if u < city.slip_probability:             # slip: another neighbour instead
                        others = [c for c, _ in plain.moves_from(a["pos"])
                                  if c != nxt and abs(c[0] - a["pos"][0]) + abs(c[1] - a["pos"][1]) == 1]
                        if others:
                            nxt = others[int(pick * len(others))]
                            log.slips += 1
                            if record:
                                marks.append(dict(step=step, kind="slip", cell=nxt, van=v))
                    jump = abs(nxt[0] - a["pos"][0]) + abs(nxt[1] - a["pos"][1]) > 1
                    c = float(city.tunnel_cost) if jump else float(plain.cost_map[nxt])
                    mult = 1.0 if jump else world.travel[t][nxt] + (0.3 if world.worn[v] else 0.0)
                    a["time"] += c * mult
                    a["cost"] += c
                    log.delay_time += c * (mult - 1)
                    vans[v].energy -= c
                    if vans[v].energy < 0:                    # empty on the road: battery swap
                        vans[v].energy += day.battery
                        a["time"] += SWAP_DELAY
                        log.battery_swaps += 1
                    a["pos"] = nxt
                    a["path"].append(nxt)
                    for i, pid in enumerate(a["pids"]):
                        if day.parcels[pid].cell == nxt and pid not in delivered:
                            slot_done = t + int(a["time"] // slot_time)
                            delivered[pid] = slot_done
                            if record:
                                marks.append(dict(step=step, kind="drop", cell=nxt, van=v))
                    if nxt == target:
                        a["targets"].pop(0)
                contact()                                     # a van drove into a rival
                # rivals move every second step (half speed), toward the nearest active van
                if step % 2 == 0:
                    for k, r in enumerate(rivals):
                        live = [a["pos"] for a in active.values() if a["targets"]]
                        if not live:
                            break
                        if rest[k]:
                            rest[k] -= 1
                            continue
                        goal = min(live, key=lambda p: self.game.rsteps[r].get(p, 99))
                        moves = [m for _, m in self.game.rival_moves[r] if m != day.depot]
                        rivals[k] = min(moves, key=lambda m: self.game.rsteps[m].get(goal, 99))
                        tracks[k].append(rivals[k])
                    contact()                                 # a rival drove into a van
                snap()
                if step > 2000:
                    raise RuntimeError("trip did not finish")
            for v, a in active.items():
                vans[v].carry = max(0.0, a["time"] - slot_time)
                log.route_cost += a["cost"]
                log.trips.append(dict(slot=t, van=v, parcels=len(a["pids"]), cost=a["cost"],
                                      time=a["time"], path=a["path"] if record else None))
            if record:
                log.rival_tracks.append(tracks)
                log.frames.append(dict(frames=frames, marks=marks))

        for p in day.parcels:
            if p.pid not in delivered:
                log.undelivered += 1
                log.deliveries[p.pid] = (None, False)
                continue
            ok = delivered[p.pid] <= original_window_end(p, day)
            log.deliveries[p.pid] = (delivered[p.pid], ok)
            log.on_time += ok
            log.late += not ok
        log.day_obj, log.world, log.assign, log.charge = day, world, assign, charge
        return log


def zone_on_time(log, city):
    """{zone: (on time, parcels)} of one day, by the zone of the delivery address."""
    out = {z: [0, 0] for z in STATES["zone"]}
    for pid, (_, ok) in log.deliveries.items():
        z = zone_of(log.day_obj.parcels[pid].cell, city.n)
        out[z][0] += ok
        out[z][1] += 1
    return out


def original_window_end(p, day):
    """Rescheduling may widen the window of a missed parcel; lateness is always
    judged against the window the customer was promised."""
    return day.original_windows[p.pid][1]
