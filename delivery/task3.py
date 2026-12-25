"""Task 3 experiments: learned tables, exact queries, rejection sampling vs exact,
zone risks per scenario, and a route that changes because of the risk."""
import numpy as np
import pandas as pd

from delivery.api import Planner
from delivery.fleet import reachable_cells
from delivery.risk import (P_EVENT, P_RUSH, P_WEATHER, P_WORN, PARENTS, QUERIES, STATES,
                           TARGET_STATE, ORDER, rejection_sampling, zone_of)

SAMPLE_SIZES = ((1_000, 20), (100_000, 5))       # (samples generated, repeats with different seeds)

SCENARIOS = [
    ("normal (no evidence)", {}, None),
    ("rain + rush hour", {"weather": "rain", "rush_hour": "yes"}, None),
    ("rush hour + public event in centre", {"rush_hour": "yes"}, {"centre": {"public_event": "yes"}}),
    ("storm + worn van", {"weather": "storm", "vehicle_condition": "worn"}, None),
]
ROUTE_SCENARIO = 2                                # the scenario used for the route example


def cpt_tables(risk):
    """Long table of every learned probability, with its count, plus the true value
    where the simulator has one directly (root nodes and public_event | zone)."""
    data, rows = risk.data, []
    truth = {"weather": dict(zip(STATES["weather"], P_WEATHER, strict=True)),
             "rush_hour": {"yes": P_RUSH, "no": 1 - P_RUSH},
             "vehicle_condition": {"worn": P_WORN, "good": 1 - P_WORN}}
    for node in ORDER:
        parents = PARENTS[node]
        combos = [()] if not parents else list(pd.MultiIndex.from_product([STATES[p] for p in parents]))
        table = risk.cpts[node]
        for col, combo in enumerate(combos):
            mask = np.ones(len(data), dtype=bool)
            for p, v in zip(parents, combo, strict=True):
                mask &= data[p].to_numpy() == v
            n_parent = int(mask.sum())
            for k, state in enumerate(STATES[node]):
                true = None
                if node in truth:
                    true = truth[node][state]
                elif node == "public_event":
                    true = P_EVENT[combo[0]] if state == "yes" else 1 - P_EVENT[combo[0]]
                rows.append(dict(node=node, parents=", ".join(f"{p}={v}" for p, v in zip(parents, combo, strict=True)) or "-",
                                 state=state, p=float(table[k, col]), parent_count=n_parent,
                                 count=int((mask & (data[node].to_numpy() == state)).sum()), true_p=true))
    return pd.DataFrame(rows)


def exact_queries(risk):
    rows = []
    for qid, var, ev, text in QUERIES:
        dist = risk.query(var, ev)
        rows.append(dict(query=qid, question=text, target=f"P({var}={TARGET_STATE[var]})",
                         evidence=", ".join(f"{k}={v}" for k, v in ev.items()), exact=dist[TARGET_STATE[var]]))
    prior = risk.query("vehicle_condition")["worn"]
    rows.append(dict(query="Q4-", question="Explaining away (0): prior, no evidence",
                     target="P(vehicle_condition=worn)", evidence="-", exact=prior))
    return pd.DataFrame(rows)


def sampling_vs_exact(risk):
    per, rows = [], []
    for qid, var, ev, _ in QUERIES:
        exact = risk.query(var, ev)[TARGET_STATE[var]]
        for n, reps in SAMPLE_SIZES:
            for rep in range(reps):
                est, acc, sec = rejection_sampling(risk.cpts, var, ev, n, seed=1000 * rep + n % 997)
                per.append(dict(query=qid, samples=n, rep=rep, exact=exact,
                                estimate=est[TARGET_STATE[var]], accepted=acc, seconds=sec))
    per = pd.DataFrame(per)
    per["abs_error"] = (per.estimate - per.exact).abs()
    for (qid, n), g in per.groupby(["query", "samples"], sort=False):
        rows.append(dict(query=qid, samples=n, repeats=len(g), exact=g.exact.iloc[0],
                         mean_estimate=g.estimate.mean(), sd_estimate=g.estimate.std(ddof=1),
                         mean_abs_error=g.abs_error.mean(), max_abs_error=g.abs_error.max(),
                         accepted_mean=g.accepted.mean(), acceptance_rate=g.accepted.mean() / n,
                         seconds=g.seconds.mean()))
    return per, pd.DataFrame(rows)


def scenario_risks(risk):
    rows = []
    for name, ev, zev in SCENARIOS:
        _, zr = risk.risk_cost_map(ev, zev)
        rows.append(dict(scenario=name, **{f"P(delay) {z}": p for z, p in zr.items()},
                         **{f"multiplier {z}": 1 + risk.lam * p for z, p in zr.items()}))
    return pd.DataFrame(rows)


def leg_cost(planner, path):
    return sum(dict(planner.moves_from(a))[b] for a, b in zip(path, path[1:], strict=False))


def route_change(risk):
    """Find the cross-town leg whose route changes most under ROUTE_SCENARIO, and
    compare the plain and risk-aware routes. Also report the full delivery tour."""
    city = risk.city
    name, ev, zev = SCENARIOS[ROUTE_SCENARIO]
    cm, zr = risk.risk_cost_map(ev, zev)
    plain, aware = Planner(city), Planner(city, cost_map=cm)
    cells = reachable_cells(city, plain)
    lo, hi = city.n // 3, city.n - 1 - city.n // 3
    sides = {"west": [x for x in cells if x[1] <= 1 and lo <= x[0] <= hi],
             "east": [x for x in cells if x[1] >= city.n - 2 and lo <= x[0] <= hi],
             "north": [x for x in cells if x[0] <= 1 and lo <= x[1] <= hi],
             "south": [x for x in cells if x[0] >= city.n - 2 and lo <= x[1] <= hi]}
    best, changed, total = None, 0, 0
    for a_side, b_side in (("west", "east"), ("east", "west"), ("north", "south"), ("south", "north")):
        for a in sides[a_side]:
            for b in sides[b_side]:
                p0, p1 = plain.path(a, b), aware.path(a, b)
                total += 1
                if p0 == p1:
                    continue
                changed += 1
                gain = sum(zone_of(x, city.n) == "centre" for x in p0) - sum(zone_of(x, city.n) == "centre" for x in p1)
                key = (gain, -abs(leg_cost(plain, p1) - leg_cost(plain, p0)))
                if best is None or key > best[0]:
                    best = (key, a, b, p0, p1)
    _, a, b, p0, p1 = best

    def describe(label, path):
        risk_cells = [zr[zone_of(x, city.n)] for x in path[1:]]
        return dict(route=label, cells=len(path) - 1,
                    centre_cells=sum(zone_of(x, city.n) == "centre" for x in path[1:]),
                    plain_cost=leg_cost(plain, path), risk_aware_cost=leg_cost(aware, path),
                    expected_delayed_cells=float(np.sum(risk_cells)))

    legs = pd.DataFrame([describe("plain (OEL costs)", p0), describe("risk-aware", p1)])
    legs.insert(0, "leg", f"{a} -> {b}")
    tour0, k0 = plain.plan(city.start, city.stops)
    tour1, k1 = aware.plan(city.start, city.stops)
    order = lambda tour: " ".join(str(city.stops.index(x) + 1) for x in tour if x in city.stops)
    tours = pd.DataFrame([dict(route="plain", cost_own_costs=k0, stop_order=order(tour0)),
                          dict(route="risk-aware", cost_own_costs=k1, stop_order=order(tour1))])
    tours["same_cells"] = tour0 == tour1
    info = dict(scenario=name, pairs=total, changed=changed, a=a, b=b, p0=p0, p1=p1, zone_risk=zr)
    return legs, tours, info
