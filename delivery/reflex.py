"""Part A.4: a simple reflex agent, to show why it fails in our city.

Percept: the agent's own cell, which neighbour cells are free, and the compass
offset to the nearest undelivered stop (like a GPS bearing). No memory.

Rule: if on a stop, deliver. Otherwise step to the free neighbour that is
closest (Manhattan) to the nearest undelivered stop; ties go to the cheaper
terrain, then to a fixed direction order. It never stays still.

Because the agent has no memory and the rule is deterministic, its whole
situation is (position, delivered set). If that pair ever repeats, the agent
is in a loop it can never leave, which proves the failure.
"""
import itertools

MOVES = ((-1, 0), (1, 0), (0, -1), (0, 1))   # N, S, W, E


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def reflex_step(city, cost_map, pos, remaining, moves=MOVES):
    target = min(remaining, key=lambda s: manhattan(pos, s))
    options = []
    for order, (dr, dc) in enumerate(moves):
        nxt = (pos[0] + dr, pos[1] + dc)
        if city.is_free(*nxt):
            options.append((manhattan(nxt, target), cost_map[nxt], order, nxt))
    return min(options)[3]


def run_reflex(city, cost_map, max_steps=500, moves=MOVES):
    """Simulate the reflex agent. Returns a dict describing what happened."""
    pos, remaining = city.start, set(city.stops)
    seen = {}                       # (pos, remaining) -> step index
    path, cost = [pos], 0.0
    for step in range(max_steps):
        remaining.discard(pos)
        if not remaining:
            return {"outcome": "delivered all", "path": path, "cost": cost, "steps": step}
        key = (pos, frozenset(remaining))
        if key in seen:
            loop = path[seen[key]:]
            return {"outcome": "stuck in loop", "path": path, "cost": cost, "steps": step,
                    "loop": loop, "delivered": len(city.stops) - len(remaining),
                    "target": min(remaining, key=lambda s: manhattan(pos, s))}
        seen[key] = step
        pos = reflex_step(city, cost_map, pos, remaining, moves)
        cost += cost_map[pos]
        path.append(pos)
    return {"outcome": "step limit", "path": path, "cost": cost, "steps": max_steps}


def all_tie_break_orders(city, cost_map):
    """Run the agent with each of the 24 direction orders used to break ties,
    to show the failure is not just bad luck in one tie-break choice."""
    rows = []
    names = {(-1, 0): "N", (1, 0): "S", (0, -1): "W", (0, 1): "E"}
    for moves in itertools.permutations(MOVES):
        run = run_reflex(city, cost_map, moves=moves)
        rows.append({"tie_break_order": "".join(names[m] for m in moves),
                     "outcome": run["outcome"], "steps": run["steps"],
                     "parcels_delivered": run.get("delivered", len(city.stops)),
                     "loop_cells": " ".join(map(str, run.get("loop", [])[:-1]))})
    return rows
