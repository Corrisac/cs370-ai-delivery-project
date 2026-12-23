"""Part B experiments. Each function returns a pandas DataFrame (or dict) that
run_all.py stamps and saves."""
import time
import tracemalloc
from collections import deque
from dataclasses import replace
from statistics import median

import pandas as pd

from delivery.problem import DeliveryProblem
from delivery.search import bfs, ucs, dls, ids, greedy, astar
from delivery.heuristics import heuristic_set, ablation_set, make_ptm, make_sum_mean
from delivery.checks import true_cost_to_go, check_heuristic

IDS_BUDGET = 300_000        # expansions; IDS/DLS cannot finish the full problem anyway
                            # (see B_ids_memory: x5 work per 2 extra moves, route is ~50 moves)


TIMING_RUNS = 3             # reported runtime = median of this many runs


def measure(fn):
    """Median runtime of TIMING_RUNS plain runs, then one run under tracemalloc for peak memory."""
    runs = [fn() for _ in range(TIMING_RUNS)]
    res = runs[0]
    res.runtime = median(r.runtime for r in runs)
    tracemalloc.start()
    fn()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return res, peak / 1024


def row(res, peak_kib, **extra):
    return {**extra, "algorithm": res.algorithm, "outcome": res.outcome, "path_cost": res.cost,
            "moves": len(res.actions) if res.solved else None, "nodes_expanded": res.expanded,
            "max_nodes_stored": res.max_stored, "runtime_ms": res.runtime * 1e3,
            "peak_memory_kib": peak_kib}


def stop_order(problem, states):
    order, mask = [], states[0][2]
    for s in states[1:]:
        new = s[2] & ~mask
        if new:
            order.append(problem.stops[new.bit_length() - 1])
        mask = s[2]
    return order


def algorithms(problem, ids_budget=IDS_BUDGET):
    h = make_ptm(problem)
    depth = bfs(problem).actions                     # BFS depth, used for the one DLS run
    return {
        "BFS": lambda: bfs(problem),
        "UCS": lambda: ucs(problem),
        "DLS": lambda: dls(problem, len(depth), max_expansions=ids_budget),
        "IDS": lambda: ids(problem, max_expansions=ids_budget),
        "Greedy (PTM)": lambda: greedy(problem, h),
        "A* (PTM)": lambda: astar(problem, h),
    }


def compare_algorithms(city, ids_budget=IDS_BUDGET):
    problem = DeliveryProblem(city)
    rows, results = [], {}
    for name, fn in algorithms(problem, ids_budget).items():
        res, peak = measure(fn)
        res.algorithm = name
        results[name] = res
        rows.append(row(res, peak))
    return pd.DataFrame(rows), results


def compare_heuristics(city):
    problem = DeliveryProblem(city)
    h_star = true_cost_to_go(problem)
    optimum = h_star[problem.initial_state()]
    rows = []
    for name, h in heuristic_set(problem).items():
        res, peak = measure(lambda: astar(problem, h, name=f"A* + {name}"))
        check = check_heuristic(problem, h, h_star)
        rows.append({"heuristic": name, "admissible": check["admissible"],
                     "states_overestimated": check["states_overestimated"],
                     "worst_overestimate": check["worst_overestimate"],
                     "consistent": check["consistent"],
                     "edges_inconsistent": check["edges_inconsistent"],
                     "mean_h_over_h_star": check["mean_h_over_h_star"],
                     "path_cost": res.cost, "optimal": abs(res.cost - optimum) < 1e-9,
                     "nodes_expanded": res.expanded, "runtime_ms": res.runtime * 1e3,
                     "peak_memory_kib": peak})
    return pd.DataFrame(rows), h_star


def ablation(city, h_star=None):
    problem = DeliveryProblem(city)
    h_star = h_star or true_cost_to_go(problem)
    rows = []
    for name, h in ablation_set(problem).items():
        res, peak = measure(lambda: astar(problem, h))
        check = check_heuristic(problem, h, h_star)
        rows.append({"variant": name, "admissible": check["admissible"],
                     "consistent": check["consistent"],
                     "mean_h_over_h_star": check["mean_h_over_h_star"],
                     "path_cost": res.cost, "nodes_expanded": res.expanded,
                     "runtime_ms": res.runtime * 1e3, "peak_memory_kib": peak})
    return pd.DataFrame(rows)


def inadmissible_gap(city):
    """Part B.4: a faster heuristic that overestimates returns a worse plan."""
    problem = DeliveryProblem(city)
    good = astar(problem, make_ptm(problem), name="A* + PTM (admissible)")
    bad = astar(problem, make_sum_mean(problem), name="A* + sum-of-distances x mean cost (inadmissible)")
    df = pd.DataFrame([{"heuristic": r.algorithm, "path_cost": r.cost, "nodes_expanded": r.expanded,
                        "runtime_ms": r.runtime * 1e3,
                        "stop_order": " -> ".join(map(str, stop_order(problem, r.states)))}
                       for r in (good, bad)])
    gap = bad.cost - good.cost
    return df, {"gap": gap, "gap_pct": 100 * gap / good.cost, "good": good, "bad": bad}


def _cells_by_depth(city):
    """BFS move-distance from the start to every reachable cell (tunnels count as one move)."""
    problem = DeliveryProblem(city)
    depth, q = {city.start: 0}, deque([city.start])
    while q:
        cell = q.popleft()
        for _, (r, c, _), _ in problem.successors((*cell, 0)):
            if (r, c) not in depth:
                depth[(r, c)] = depth[cell] + 1
                q.append((r, c))
    return depth


MEMORY_CAP = 70             # stored nodes allowed in the IDS vs A* study


def ids_memory_study(city, depths=range(2, 17, 2), memory_limit=MEMORY_CAP, budget=3_000_000):
    """Part B.5: single-delivery sub-problems of growing depth. IDS keeps only the
    current path (memory grows with depth), A* keeps every node it reached. With a
    cap on stored nodes, A* fails once its frontier outgrows the cap, while IDS keeps
    fitting but its run time grows exponentially."""
    depth_of = _cells_by_depth(city)
    rows = []
    for d in depths:
        cells = [cell for cell, dd in depth_of.items() if dd == d]
        if not cells:                                  # no cell is that far from this depot
            break
        target = min(cells)
        sub = replace(city, stops=[target], ice_cream_stop=target)
        problem = DeliveryProblem(sub)
        h = make_ptm(problem)
        a_free = astar(problem, h)
        a_cap = astar(problem, h, max_stored=memory_limit)
        t0 = time.perf_counter()
        i_res = ids(problem, max_expansions=budget, max_stored=memory_limit)
        rows.append({"target": str(target), "depth_moves": d,
                     "A*_nodes_stored": a_free.max_stored, "A*_expanded": a_free.expanded,
                     "A*_cost": a_free.cost,
                     f"A*_with_cap_{memory_limit}": a_cap.outcome,
                     "IDS_nodes_stored": i_res.max_stored, "IDS_expanded": i_res.expanded,
                     "IDS_cost": i_res.cost, f"IDS_with_cap_{memory_limit}": i_res.outcome,
                     "IDS_runtime_s": time.perf_counter() - t0})
        if i_res.outcome == "expansion limit":
            break
    return pd.DataFrame(rows)


def memory_cap_full_problem(city, caps=(100, 250, 500, 1000, 1500, 2500)):
    problem = DeliveryProblem(city)
    h = make_ptm(problem)
    rows = []
    for cap in caps:
        a = astar(problem, h, max_stored=cap)
        rows.append({"memory_cap_nodes": cap, "A*_outcome": a.outcome, "A*_cost": a.cost,
                     "A*_expanded": a.expanded})
    return pd.DataFrame(rows)


def fog_study(city, radii=(1, 2, 3, 4, 5, 8)):
    """The fogged agent on this city at several view radii, always including the city's own."""
    from delivery.fog import run_fog_agent
    rows, trails = [], {}
    for r in sorted({*radii, city.fog_radius}):
        out = run_fog_agent(replace(city, fog_radius=r))
        trails[r] = out["trail"]
        rows.append({"fog_radius": r, "outcome": out["outcome"], "path_cost": out["cost"],
                     "moves": len(out["trail"]) - 1, "replans": out["replans"],
                     "cells_seen": out["cells_seen"], "nodes_expanded_total": out["expanded"]})
    return pd.DataFrame(rows), trails


def melt_effect(city):
    """Does the ice cream change the best stop order? Compare with melt_penalty = 0."""
    rows = []
    for penalty in sorted({0, 1, 2, 3, city.melt_penalty}):
        c = replace(city, melt_penalty=penalty)
        problem = DeliveryProblem(c)
        res = astar(problem, make_ptm(problem))
        terrain_only = sum(problem.cost_map[s[0], s[1]] if a != "JUMP" else c.tunnel_cost
                           for a, s in zip(res.actions, res.states[1:]))
        rows.append({"melt_penalty": penalty, "path_cost": res.cost, "terrain_cost_only": terrain_only,
                     "moves": len(res.actions),
                     "stop_order": " -> ".join(map(str, stop_order(problem, res.states)))})
    return pd.DataFrame(rows)
