"""Task 2 experiments: every solver on 10 daily days and 10 stress-test days.

Day 0 of each size is "the" instance; days 1-9 use other seeds of the same
generator, so the table can report means with 95% confidence intervals.
Every schedule a solver returns as solved is re-checked by FleetCSP.violations,
an independent check of all six constraints.
"""
import numpy as np
import pandas as pd

from delivery.fleet import FleetCSP, backtracking, make_day, make_planners, min_conflicts
from delivery.partc import mean_ci

DAYS = range(10)
BT_LIMIT = 20_000           # assignments tried before backtracking gives up
MC_LIMIT = 20_000           # min-conflicts steps

SOLVERS = [
    ("BT (plain)", lambda csp, s: backtracking(csp, mrv=False, forward_check=False, value_order=False,
                                               max_assignments=BT_LIMIT)),
    ("BT + MRV", lambda csp, s: backtracking(csp, mrv=True, forward_check=False, max_assignments=BT_LIMIT)),
    ("BT + FC", lambda csp, s: backtracking(csp, mrv=False, forward_check=True, max_assignments=BT_LIMIT)),
    ("BT + MRV + FC", lambda csp, s: backtracking(csp, max_assignments=BT_LIMIT)),
    ("Min-conflicts", lambda csp, s: min_conflicts(csp, max_steps=MC_LIMIT, seed=s)),
]


def days(city, planners=None):
    planners = planners or make_planners(city)
    ext = city.project
    out = []
    for size, n in (("daily", ext["parcels_per_day"]), ("stress", ext["stress_test_parcels"])):
        for s in DAYS:
            out.append((size, s, make_day(city, n, seed=s, planners=planners, label=f"{size}-{s}")))
    return out


def run(city, planners=None):
    rows, keep = [], {}
    for size, s, day in days(city, planners):
        for name, solve in SOLVERS:
            csp = FleetCSP(day)
            r = solve(csp, s)
            bad = csp.violations(r.assign, r.charge) if r.solved else []
            assert not bad, f"{name} returned an invalid schedule on {day.label}: {bad[:3]}"
            trips = len(set(r.assign.values())) if r.solved else np.nan
            rows.append(dict(instance=size, parcels=len(day.parcels), day=s, method=name,
                             solved=r.solved, outcome=r.outcome, assignments=r.assignments,
                             backtracks=r.backtracks, runtime_s=r.runtime, tour_evaluations=r.tour_evals,
                             trips=trips,
                             route_cost=csp.schedule_cost(r.assign) if r.solved else np.nan))
            if s == 0:
                keep[(size, name)] = (day, csp, r)
    return pd.DataFrame(rows), keep


def summarise(df):
    out = []
    for (size, name), g in df.groupby(["instance", "method"], sort=False):
        r = dict(instance=size, method=name, solved=f"{int(g.solved.sum())}/{len(g)}")
        for col in ("assignments", "runtime_s"):
            m, h, _ = mean_ci(g[col])
            r[col], r[f"{col}_ci"] = m, h
        ok = g[g.solved]
        for col in ("trips", "route_cost"):
            m, h, _ = mean_ci(ok[col]) if len(ok) else (np.nan, np.nan, 0)
            r[f"{col}_if_solved"], r[f"{col}_ci"] = m, h
        out.append(r)
    return pd.DataFrame(out)


def schedule_table(day, csp, res):
    """One row per trip of a solved schedule."""
    trips = {}
    for i, val in res.assign.items():
        trips.setdefault(val, []).append(i)
    rows = []
    for (v, t), pids in sorted(trips.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        rows.append(dict(slot=t, vehicle=v, parcels=len(pids),
                         classes=", ".join(sorted({day.parcels[i].cls for i in pids})),
                         tunnels="closed" if t in day.tunnel_closed else "open",
                         tour_cost=csp.tour_cost(t, pids),
                         parcel_ids=" ".join(str(i) for i in sorted(pids))))
    for v, c in sorted(res.charge.items()):
        rows.append(dict(slot=c, vehicle=v, parcels=0, classes="CHARGING", tunnels="",
                         tour_cost=0.0, parcel_ids=""))
    return pd.DataFrame(rows).sort_values(["slot", "vehicle"]).reset_index(drop=True)
