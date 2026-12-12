"""Numerical checks of admissibility and consistency on the whole state space.

h*(s), the true cheapest cost-to-goal from every state, is computed once by running
Dijkstra backwards from all goal states over the reversed state graph. That is
only practical because our state space is small (a few thousand states); the
search algorithms themselves never use it.
"""
import heapq
from collections import defaultdict


def true_cost_to_go(problem):
    states = problem.all_states()
    reverse = defaultdict(list)                    # s' -> [(s, cost of s -> s')]
    for s in states:
        for _, nxt, cost in problem.successors(s):
            reverse[nxt].append((s, cost))
    dist = {s: 0.0 for s in states if problem.is_goal(s)}
    heap = [(0.0, s) for s in dist]
    heapq.heapify(heap)
    while heap:
        d, s = heapq.heappop(heap)
        if d > dist[s]:
            continue
        for prev, cost in reverse[s]:
            if d + cost < dist.get(prev, float("inf")):
                dist[prev] = d + cost
                heapq.heappush(heap, (d + cost, prev))
    return dist


def check_heuristic(problem, h, h_star):
    """Admissible: h(s) <= h*(s) for every state. Consistent: h(s) <= c(s, s') + h(s')
    for every edge. Returns counts of violations and the worst case of each."""
    eps = 1e-9
    adm_bad, adm_worst, con_bad, con_worst, edges = 0, 0.0, 0, 0.0, 0
    ratio = []
    for s, hs_true in h_star.items():
        hs = h(s)
        if hs > hs_true + eps:
            adm_bad += 1
            adm_worst = max(adm_worst, hs - hs_true)
        if hs_true > 0:
            ratio.append(hs / hs_true)
        for _, nxt, cost in problem.successors(s):
            edges += 1
            gap = hs - (cost + h(nxt))
            if gap > eps:
                con_bad += 1
                con_worst = max(con_worst, gap)
    return {"states": len(h_star), "edges": edges,
            "admissible": adm_bad == 0, "states_overestimated": adm_bad,
            "worst_overestimate": adm_worst,
            "consistent": con_bad == 0, "edges_inconsistent": con_bad,
            "worst_inconsistency": con_worst,
            "mean_h_over_h_star": sum(ratio) / len(ratio)}
