"""Part B.3: heuristics for the delivery problem.

Our heuristic, "portal-tour + melt" (PTM)
------------------------------------------
Relaxed problem: drop every wall and make every cell cost c_min (the cheapest
terrain). Keep the tunnels and the melting rule. In that relaxed city:

  1. Portal distance L_w(a, b): the cheapest way from a to b is either a straight
     Manhattan walk, w * |a - b|, or walk to a tunnel end, jump, and continue
     (possibly via the other tunnel too). w is the per-move weight:
     w = c_min + melt while the ice cream is in the van ("hot"), c_min after ("cold").
     Tunnel jumps weigh tunnel_cost (+ melt when hot). Distances between the few
     key points (stops, tunnel ends) are precomputed with Floyd-Warshall.
  2. Tour: the van must still visit every undelivered stop, in some order. We take
     the cheapest order (Held-Karp dynamic programme over subsets; at most 6 stops),
     using hot weights for the legs before the ice-cream stop and cold weights after.

h(state) = min over the first stop s of [ L(pos, s) + cheapest tour of the rest from s ].

Why it is admissible: each real move enters a cell costing >= c_min and changes the
Manhattan position by 1, and each real jump costs exactly tunnel_cost; the melt is
paid on the same moves in both problems. So any real route costs at least as much as
the same route in the relaxed city, which costs at least the relaxed optimum: h.
Why it is consistent: h is the exact optimal cost of the relaxed problem, and every
real step is also a relaxed step of no larger cost, so h(n) <= c(n, n') + h(n').
Both are also checked numerically on every state and edge of our instance
(delivery/checks.py).

What is new compared with the textbook heuristics: it is tunnel-aware (plain
Manhattan is NOT admissible once teleports exist), it plans the stop ORDER rather
than looking at one stop, and it prices the melting ice cream.
"""
import itertools
from functools import lru_cache

INF = float("inf")


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PortalMetric:
    """Lower-bound distance with per-move weight w and per-jump weight j."""

    def __init__(self, tunnels, key_points, w, j, use_tunnels=True):
        self.w, self.ends = w, [e for t in tunnels for e in t] if use_tunnels else []
        pts = list(dict.fromkeys(list(key_points) + self.ends))
        self.idx = {p: i for i, p in enumerate(pts)}
        d = [[w * manhattan(a, b) for b in pts] for a in pts]
        if use_tunnels:
            for a, b in tunnels:
                ia, ib = self.idx[a], self.idx[b]
                d[ia][ib] = d[ib][ia] = min(d[ia][ib], j)
        for k, i, m in itertools.product(range(len(pts)), repeat=3):   # Floyd-Warshall
            if d[i][k] + d[k][m] < d[i][m]:
                d[i][m] = d[i][k] + d[k][m]
        self.d = d

    def __call__(self, pos, target):
        ti = self.idx[target]
        best = self.w * manhattan(pos, target)
        for e in self.ends:
            best = min(best, self.w * manhattan(pos, e) + self.d[self.idx[e]][ti])
        return best


def make_ptm(problem, use_tunnels=True, use_melt=True, use_order=True):
    """Our heuristic; the flags switch components off for the ablation study."""
    city = problem.city
    melt = city.melt_penalty if use_melt else 0
    c, tc = problem.c_min, city.tunnel_cost
    hot = PortalMetric(city.tunnels, problem.stops, c + melt, tc + melt, use_tunnels)
    cold = PortalMetric(city.tunnels, problem.stops, c, tc, use_tunnels)
    stops, ice, k = problem.stops, problem.ice_bit, len(problem.stops)

    def leg(remaining_mask, a, b):
        """Weight of a leg travelled while `remaining_mask` stops are undelivered."""
        return (hot if remaining_mask & ice else cold)(a, b)

    @lru_cache(maxsize=None)
    def tour(remaining, first):
        """Cheapest relaxed cost to visit all of `remaining` after arriving at stop `first`
        (first is in remaining and is delivered on arrival)."""
        rest = remaining & ~(1 << first)
        if not rest:
            return 0.0
        return min(leg(rest, stops[first], stops[t]) + tour(rest, t)
                   for t in range(k) if rest >> t & 1)

    def h(state):
        r, col, mask = state
        remaining = problem.full_mask & ~mask
        if not remaining:
            return 0.0
        pos = (r, col)
        options = [(i, leg(remaining, pos, stops[i])) for i in range(k) if remaining >> i & 1]
        if not use_order:                       # ablation: just the farthest stop
            return max(d for _, d in options)
        return min(d + tour(remaining, i) for i, d in options)

    return h


def make_textbook(problem, kind):
    """Baselines suggested in the brief (no tunnels, no melt, one stop only)."""
    c = problem.c_min

    def h(state):
        remaining = [s for i, s in enumerate(problem.stops) if not state[2] >> i & 1]
        if not remaining:
            return 0.0
        dists = [manhattan(state[:2], s) for s in remaining]
        return c * (min(dists) if kind == "nearest" else max(dists))

    return h


def make_portal_single(problem, kind):
    """Tunnel-aware versions of the two baselines (admissible)."""
    m = PortalMetric(problem.city.tunnels, problem.stops, problem.c_min, problem.city.tunnel_cost)

    def h(state):
        remaining = [s for i, s in enumerate(problem.stops) if not state[2] >> i & 1]
        if not remaining:
            return 0.0
        dists = [m(state[:2], s) for s in remaining]
        return min(dists) if kind == "nearest" else max(dists)

    return h


def make_sum_mean(problem):
    """Part B.4: a cheap but INADMISSIBLE heuristic. Adds the Manhattan distance to
    every undelivered stop and multiplies by the mean terrain cost. It overestimates
    because one route usually serves several stops, and the mean cost is above c_min."""
    mean_c = sum(problem.city.terrain_cost.values()) / len(problem.city.terrain_cost)

    def h(state):
        return mean_c * sum(manhattan(state[:2], s) for i, s in enumerate(problem.stops)
                            if not state[2] >> i & 1)

    return h


def heuristic_set(problem):
    """Name -> heuristic, used by the experiments."""
    return {
        "zero (= UCS)": lambda s: 0.0,
        "B1 Manhattan x c_min, nearest stop": make_textbook(problem, "nearest"),
        "B2 Manhattan x c_min, farthest stop": make_textbook(problem, "farthest"),
        "B1t tunnel-aware nearest": make_portal_single(problem, "nearest"),
        "B2t tunnel-aware farthest": make_portal_single(problem, "farthest"),
        "PTM (ours)": make_ptm(problem),
    }


def ablation_set(problem):
    return {
        "PTM full": make_ptm(problem),
        "PTM without tunnels": make_ptm(problem, use_tunnels=False),
        "PTM without melt": make_ptm(problem, use_melt=False),
        "PTM without stop order": make_ptm(problem, use_order=False),
        "PTM without melt and order": make_ptm(problem, use_melt=False, use_order=False),
    }
