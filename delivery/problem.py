"""Part B.2: the whole delivery task as ONE search problem.

State: (row, col, mask)
    mask is a bitmask of delivered stops: bit i set = stop i delivered.
    Load and "is the ice cream still in the van" both follow from mask, so the
    state needs nothing more for the tunnel and ice-cream twists. Fog does not
    change this state either: under fog the agent searches this same problem on
    its *belief* map (see delivery/fog.py), and keeps the revealed map as its
    internal model outside the search.

Actions: move N/S/W/E into a free cell, or JUMP through a tunnel when standing on
a tunnel end. A parcel is delivered automatically on entering its stop.

Step cost: terrain cost of the cell entered (or tunnel_cost for a jump)
           + melt_penalty if the ice cream is still in the van (third twist).

Goal: mask has every bit set (all parcels delivered). The route ends at the last
stop; the brief does not ask the van to return to the depot.
"""
import numpy as np

from delivery.costmap import cost_map_vectorised

MOVES = {"N": (-1, 0), "S": (1, 0), "W": (0, -1), "E": (0, 1)}


class DeliveryProblem:
    def __init__(self, city, cost_map=None, start_state=None):
        """`cost_map` lets the fog agent search its belief map instead of the true one;
        `start_state` lets it replan from where it is now."""
        self.city = city
        self.start_state = start_state
        self.cost_map = cost_map_vectorised(city.grid, city.terrain_cost) if cost_map is None else cost_map
        self.n = self.cost_map.shape[0]
        self.stops = list(city.stops)
        self.stop_bit = {s: 1 << i for i, s in enumerate(self.stops)}
        self.full_mask = (1 << len(self.stops)) - 1
        self.ice_bit = self.stop_bit[city.ice_cream_stop]
        self.tunnel_exit = {}
        for a, b in city.tunnels:
            self.tunnel_exit[a], self.tunnel_exit[b] = b, a
        self.c_min = float(min(city.terrain_cost.values()))

    def deliver(self, pos, mask):
        return mask | self.stop_bit.get(pos, 0)

    def initial_state(self):
        if self.start_state is not None:
            return self.start_state
        r, c = self.city.start
        return (r, c, self.deliver((r, c), 0))

    def is_goal(self, state):
        return state[2] == self.full_mask

    def melt(self, mask):
        return 0 if mask & self.ice_bit else self.city.melt_penalty

    def successors(self, state):
        """Yield (action, next_state, step_cost)."""
        r, c, mask = state
        melt = self.melt(mask)
        cm = self.cost_map
        for action, (dr, dc) in MOVES.items():
            nr, nc = r + dr, c + dc
            if 0 <= nr < self.n and 0 <= nc < self.n:
                step = cm[nr, nc]
                if step != np.inf:
                    yield action, (nr, nc, self.deliver((nr, nc), mask)), float(step) + melt
        exit_cell = self.tunnel_exit.get((r, c))
        if exit_cell is not None:
            yield "JUMP", (*exit_cell, self.deliver(exit_cell, mask)), float(self.city.tunnel_cost) + melt

    def path_cost(self, states):
        """Recompute the cost of a state sequence (used to verify results)."""
        total = 0.0
        for a, b in zip(states, states[1:]):
            total += next(cost for _, s, cost in self.successors(a) if s == b)
        return total

    def all_states(self):
        """Every reachable state, by plain graph traversal (for checks, not for solving)."""
        start = self.initial_state()
        seen, stack = {start}, [start]
        while stack:
            for _, nxt, _ in self.successors(stack.pop()):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return seen
