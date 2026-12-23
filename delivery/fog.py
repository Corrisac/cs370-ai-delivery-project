"""Fog twist: a model-based agent that plans on what it has seen and replans.

The agent sees cells within Chebyshev distance `fog_radius`. The tunnel network is
public knowledge, like a metro map: the agent knows every tunnel end from the start,
and fog hides only terrain and blocked cells. Its internal model
is a belief cost map: cells it has seen have their true cost (inf if blocked),
cells it has not seen are assumed to be free road (cost c_min). Assuming the
cheapest case keeps the plan optimistic, so the agent explores toward unknown
areas instead of avoiding them, and our heuristic stays admissible on the
belief map (it only ever uses c_min, tunnels and the melt rule).

Loop: plan with A* on the belief map -> take one step -> reveal new cells ->
if any cell on the rest of the plan turned out different from what was
assumed, replan from the current state.
"""
import numpy as np

from delivery.problem import DeliveryProblem
from delivery.costmap import cost_map_vectorised
from delivery.search import astar
from delivery.heuristics import make_ptm


def run_fog_agent(city, planner=astar, make_h=make_ptm, max_steps=2000):
    true_map = cost_map_vectorised(city.grid, city.terrain_cost)
    true_problem = DeliveryProblem(city, true_map)
    belief = np.full_like(true_map, min(city.terrain_cost.values()))
    known = np.zeros(true_map.shape, dtype=bool)
    n, rad = city.n, city.fog_radius

    def reveal(r, c):
        r0, r1, c0, c1 = max(0, r - rad), min(n, r + rad + 1), max(0, c - rad), min(n, c + rad + 1)
        belief[r0:r1, c0:c1] = true_map[r0:r1, c0:c1]
        known[r0:r1, c0:c1] = True

    state = true_problem.initial_state()
    reveal(*state[:2])
    trail, cost, replans, expanded, plan = [state], 0.0, 0, 0, []
    while not true_problem.is_goal(state) and len(trail) < max_steps:
        if not plan:
            problem = DeliveryProblem(city, belief.copy(), start_state=state)
            res = planner(problem, make_h(problem))
            expanded += res.expanded
            if not res.solved:
                return {"outcome": "no route on belief map", "trail": trail, "cost": cost,
                        "replans": replans, "expanded": expanded}
            plan = res.states[1:]
            replans += 1
            assumed = belief.copy()
        nxt = plan.pop(0)
        cost += next(c for _, s, c in true_problem.successors(state) if s == nxt)
        state = nxt
        trail.append(state)
        reveal(*state[:2])
        # replan if the rest of the plan crosses a cell that is not what we assumed
        if any(belief[r, c] != assumed[r, c] for r, c, _ in plan):
            plan = []
    return {"outcome": "delivered all" if true_problem.is_goal(state) else "step limit",
            "trail": trail, "cost": cost, "replans": replans - 1, "plans_made": replans,
            "expanded": expanded, "cells_seen": int(known.sum())}
