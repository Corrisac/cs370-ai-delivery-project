"""The two entry points the project brief asks the OEL code to expose (Section 1):

    plan(start, goals) -> (route, cost)   route = list of cells, our A* + PTM planner
    cost(a, b)        -> float            cheapest travel cost from cell a to cell b

Every project task calls these instead of re-implementing search. A Planner can
be built on any cost map, so Task 3 builds one on the risk-aware costs and the
rest of the system does not change.

`cost(a, b)` comes from a backward Dijkstra from b over single cells (terrain
cost of each cell entered, tunnel jumps included), cached per target, so after
the first call every query is a table lookup. It leaves out the ice-cream melt,
which depends on what is still in the van; `plan` includes it.
"""
import heapq
from dataclasses import replace

import numpy as np

from delivery.costmap import cost_map_vectorised
from delivery.heuristics import make_ptm
from delivery.problem import DeliveryProblem, MOVES
from delivery.search import astar


class Planner:
    def __init__(self, city, cost_map=None):
        self.city = city
        self.cost_map = cost_map_vectorised(city.grid, city.terrain_cost) if cost_map is None else cost_map
        self.n = self.cost_map.shape[0]
        self.tunnel_exit = {}
        for a, b in city.tunnels:
            self.tunnel_exit[a], self.tunnel_exit[b] = b, a
        self._dist_to = {}

    # ----------------------------------------------------------- cost(a, b)
    def dist_to(self, target):
        """n x n array: cheapest cost from every cell to `target` (inf if unreachable)."""
        target = tuple(target)
        if target in self._dist_to:
            return self._dist_to[target]
        n, cm = self.n, self.cost_map
        dist = np.full((n, n), np.inf)
        dist[target] = 0.0
        heap = [(0.0, target)]
        while heap:
            d, (r, c) = heapq.heappop(heap)
            if d > dist[r, c]:
                continue
            # predecessors p of u=(r,c): moving p -> u costs the terrain cost of u
            step_in = cm[r, c]
            for dr, dc in MOVES.values():
                pr, pc = r + dr, c + dc
                if 0 <= pr < n and 0 <= pc < n and cm[pr, pc] != np.inf and d + step_in < dist[pr, pc]:
                    dist[pr, pc] = d + step_in
                    heapq.heappush(heap, (d + step_in, (pr, pc)))
            other = self.tunnel_exit.get((r, c))       # jumping other -> u costs tunnel_cost
            if other is not None and d + self.city.tunnel_cost < dist[other]:
                dist[other] = d + self.city.tunnel_cost
                heapq.heappush(heap, (d + self.city.tunnel_cost, other))
        self._dist_to[target] = dist
        return dist

    def cost(self, a, b):
        return float(self.dist_to(b)[tuple(a)])

    def path(self, a, b):
        """Cheapest cell path a -> b, read off the cached distance table."""
        dist, cur, out = self.dist_to(b), tuple(a), [tuple(a)]
        if dist[cur] == np.inf:
            return None
        while cur != tuple(b):
            best = None
            for nxt, step in self.moves_from(cur):
                if abs(step + dist[nxt] - dist[cur]) < 1e-9:
                    best = nxt
                    break
            cur = best
            out.append(cur)
        return out

    def moves_from(self, cell):
        r, c = cell
        for dr, dc in MOVES.values():
            nr, nc = r + dr, c + dc
            if 0 <= nr < self.n and 0 <= nc < self.n and self.cost_map[nr, nc] != np.inf:
                yield (nr, nc), float(self.cost_map[nr, nc])
        other = self.tunnel_exit.get(cell)
        if other is not None:
            yield other, float(self.city.tunnel_cost)

    # ------------------------------------------------------ plan(start, goals)
    def plan(self, start, goals):
        """Optimal route that visits every goal (any order), with the ice-cream melt
        if the ice-cream stop is among the goals. Returns (cells, cost)."""
        start, goals = tuple(start), [tuple(g) for g in goals]
        goals = [g for g in dict.fromkeys(goals) if g != start]
        if not goals:
            return [start], 0.0
        ice = self.city.ice_cream_stop
        sub = replace(self.city, start=start, stops=goals,
                      ice_cream_stop=ice if ice in goals else goals[0],
                      melt_penalty=self.city.melt_penalty if ice in goals else 0)
        problem = DeliveryProblem(sub, cost_map=self.cost_map)
        res = astar(problem, make_ptm(problem), name="A*+PTM")
        if not res.solved:
            return None, float("inf")
        return [(r, c) for r, c, _ in res.states], res.cost


_default = None


def default_planner():
    global _default
    if _default is None:
        from delivery.instance import load_city
        _default = Planner(load_city())
    return _default


def plan(start, goals):
    return default_planner().plan(start, goals)


def cost(a, b):
    return default_planner().cost(a, b)
