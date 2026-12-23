"""Part C: compare every algorithm and heuristic on our city plus N random
scenarios, reported as mean with 95% confidence interval.

Scenarios are seeded from our CMS IDs: scenario i is the city that
oel_instance.make_instance generates for CMS_IDS + ["SCENARIO-i"], so it has its
own grid size (20-40), terrain costs, obstacles, start and 3-6 stops, and anyone can
regenerate it. Each scenario keeps OUR twist rules (tunnels placed from its own id,
ice cream on its farthest stop, same tunnel cost and melt penalty); the search
runs with full knowledge of the map, as in Part B.1.
"""
import math

import numpy as np
import pandas as pd
from scipy import stats

from members import CMS_IDS
from delivery.instance import load_city
from delivery.problem import DeliveryProblem
from delivery.search import bfs, ucs, dls, ids, greedy, astar
from delivery.heuristics import heuristic_set, ablation_set, make_ptm
from delivery.partb import measure                    # median runtime of 3 runs + peak memory

N_SCENARIOS = 20
SCENARIO_IDS_BUDGET = 30_000      # IDS/DLS expansion cap per scenario (they almost never finish;
                                  # Part B.5 shows why, so a bigger cap only costs time)


def scenario_cities(base_city, n=N_SCENARIOS):
    """Our own city first, then n seeded random scenarios."""
    cities = [("our city", base_city)]
    for i in range(n):
        city = load_city({"twists": base_city.twists, "tunnel_cost": base_city.tunnel_cost,
                          "melt_penalty": base_city.melt_penalty, "fog_radius": base_city.fog_radius},
                         cms_ids=CMS_IDS + [f"SCENARIO-{i:02d}"])
        cities.append((f"S{i:02d}", city))
    return cities


def mean_ci(values, confidence=0.95):
    """Mean and half-width of the t-based confidence interval."""
    x = np.asarray([v for v in values if v is not None and not math.isnan(v)], dtype=float)
    if len(x) == 0:
        return float("nan"), float("nan"), 0
    if len(x) == 1:
        return float(x[0]), float("nan"), 1
    half = stats.t.ppf((1 + confidence) / 2, len(x) - 1) * x.std(ddof=1) / math.sqrt(len(x))
    return float(x.mean()), float(half), len(x)


def run_algorithms(cities, ids_budget=SCENARIO_IDS_BUDGET):
    rows = []
    for label, city in cities:
        problem = DeliveryProblem(city)
        h = make_ptm(problem)
        optimum = None
        depth = len(bfs(problem).actions)
        algos = {
            "BFS": lambda: bfs(problem),
            "UCS": lambda: ucs(problem),
            "DLS": lambda: dls(problem, depth, max_expansions=ids_budget),
            "IDS": lambda: ids(problem, max_expansions=ids_budget),
            "Greedy (PTM)": lambda: greedy(problem, h),
            "A* (PTM)": lambda: astar(problem, h),
        }
        for name, fn in algos.items():
            res, peak = measure(fn)
            if name == "UCS":
                optimum = res.cost
            rows.append({"scenario": label, "grid": city.n, "stops": len(city.stops),
                         "algorithm": name, "solved": res.solved,
                         "path_cost": res.cost if res.solved else None,
                         "nodes_expanded": res.expanded, "runtime_ms": res.runtime * 1e3,
                         "peak_memory_kib": peak, "max_nodes_stored": res.max_stored})
        for r in rows[-len(algos):]:
            r["cost_vs_optimal"] = r["path_cost"] / optimum if r["path_cost"] else None
    return pd.DataFrame(rows)


def run_heuristics(cities, variants="heuristics"):
    rows = []
    for label, city in cities:
        problem = DeliveryProblem(city)
        optimum = ucs(problem).cost
        hs = heuristic_set(problem) if variants == "heuristics" else ablation_set(problem)
        for name, h in hs.items():
            res, peak = measure(lambda: astar(problem, h))
            rows.append({"scenario": label, "heuristic": name, "path_cost": res.cost,
                         "cost_vs_optimal": res.cost / optimum,
                         "optimal": abs(res.cost - optimum) < 1e-9,
                         "nodes_expanded": res.expanded, "runtime_ms": res.runtime * 1e3,
                         "peak_memory_kib": peak})
    return pd.DataFrame(rows)


def summarise(df, by, metrics):
    """One row per group: '<metric>' mean, '<metric> ±95%' half-width."""
    out = []
    for key, g in df.groupby(by, sort=False):
        row = {by: key, "runs": len(g)}
        if "solved" in g:
            row["solved"] = f"{int(g.solved.sum())}/{len(g)}"
        if "optimal" in g:
            row["optimal"] = f"{int(g.optimal.sum())}/{len(g)}"
        for m in metrics:
            mean, half, n = mean_ci(g[m])
            row[m] = mean
            row[f"{m} ±95%"] = half
        out.append(row)
    return pd.DataFrame(out)
