"""Task 1: our van against an interceptor rival, with Minimax and Alpha-Beta.

The game (played on the whole OEL city)
---------------------------------------
* Players move in turns: van, rival, van, ...  One move = one cell.
* Van moves: N/S/W/E, JUMP through a tunnel, or WAIT. Its fuel pays for every
  move: terrain cost of the cell entered (tunnel_cost for a jump, 1 for a wait)
  + the ice-cream melt penalty while the ice cream is still on board.
  Fuel starts at FUEL_FACTOR x the optimal OEL tour cost.
* Rival moves: N/S/W/E or WAIT. It cannot use the tunnels and cannot enter a
  delivery stop (customers' doorsteps are protected), so it can't just park on one.
  It is a heavier vehicle: every RIVAL_REST-th round it must WAIT (default:
  every second round). At equal or 2/3 speed an interceptor that knows the
  van's route wins most games whatever the van does, so there is nothing to
  compare (docs/project_task1_rival.md gives the numbers).
* The van WINS when every stop is delivered, LOSES if the rival reaches its cell
  (an interception), and DRAWS if it runs out of fuel or the turn limit passes.
* Slip: with probability `city.slip_probability` the van's move goes to a
  random *other* neighbouring cell. The van then replans from where it ended up.

Searches (both written from scratch)
------------------------------------
`minimax` and `alphabeta` search `depth` plies (one ply = one player's move);
the van is MAX and the rival is MIN in the tree, i.e. the van assumes the
rival's reply is the one that is worst for the van. Alpha-Beta can order the
moves with the evaluation function (best first), which makes cut-offs earlier.

Evaluation function (our own design, see docs/project_task1_rival.md)
----------------------------------------------------------------------
Seven features of a non-terminal position, all cheap table lookups:
  togo      cheapest cost to finish the remaining stops (OEL cost(a, b) + tour)
  delivered number of parcels delivered
  rival     rival's step distance to the van, capped at RIVAL_CAP
  fuel      fuel left minus togo (can we still finish?), capped
  race      rival's steps to the van's next stop minus the van's (who gets there first)
  mobility  van moves that do not end next to the rival (escape routes)
  slip_risk chance that a slip on the van's next move lands it within two rival
            steps (the rival moves before the van does, so that is a capture).
            Added after the first version lost every game to slips: the search
            treats moves as certain, so it happily passed two cells from the rival.
"""
import itertools
import math
import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from delivery.api import Planner
from delivery.problem import MOVES

FUEL_FACTOR = 2.0
RIVAL_REST = 2           # rival waits on every second round (half the van's speed)
RIVAL_CAP = 6
WIN, LOSS, DRAW = 100_000.0, -100_000.0, -50_000.0

DEFAULT_WEIGHTS = dict(togo=1.0, delivered=60.0, rival=8.0, fuel=0.5, race=4.0, mobility=3.0, slip_risk=-200.0)

VAN_ACTIONS = ("N", "S", "W", "E", "JUMP", "WAIT")


@dataclass
class Stats:
    nodes: int = 0


class RivalGame:
    """Static data for one city: move tables and distance tables (built once)."""

    def __init__(self, city, planner=None, fuel_factor=FUEL_FACTOR, max_turns=None, rival_rest=RIVAL_REST):
        self.city = city
        self.rival_rest = rival_rest
        self.planner = planner or Planner(city)
        self.n = city.n
        self.stops = list(city.stops)
        self.bit = {s: 1 << i for i, s in enumerate(self.stops)}
        self.full = (1 << len(self.stops)) - 1
        self.ice_bit = self.bit[city.ice_cream_stop]
        cm = self.planner.cost_map
        free = [(r, c) for r in range(self.n) for c in range(self.n) if cm[r, c] != np.inf]
        self.free = free
        stop_set = set(self.stops)

        # van move table: cell -> [(action, next_cell, base_cost)]
        self.van_moves = {}
        for cell in free:
            moves = []
            r, c = cell
            for a, (dr, dc) in MOVES.items():
                nxt = (r + dr, c + dc)
                if 0 <= nxt[0] < self.n and 0 <= nxt[1] < self.n and cm[nxt] != np.inf:
                    moves.append((a, nxt, float(cm[nxt])))
            other = self.planner.tunnel_exit.get(cell)
            if other is not None:
                moves.append(("JUMP", other, float(city.tunnel_cost)))
            moves.append(("WAIT", cell, 1.0))
            self.van_moves[cell] = moves

        # rival move table: it never enters a stop and never jumps
        self.rival_cells = [p for p in free if p not in stop_set]
        rival_ok = set(self.rival_cells)
        self.rival_moves = {}
        for cell in self.rival_cells:
            r, c = cell
            nxts = [(a, (r + dr, c + dc)) for a, (dr, dc) in MOVES.items() if (r + dr, c + dc) in rival_ok]
            self.rival_moves[cell] = nxts + [("WAIT", cell)]

        # rival step distances (BFS through rival cells; stop cells get a distance but are not crossed)
        self.rsteps = {}
        for src in self.rival_cells:
            d = {src: 0}
            q = deque([src])
            while q:
                u = q.popleft()
                for dr, dc in MOVES.values():
                    v = (u[0] + dr, u[1] + dc)
                    if v not in d and v in self.van_moves:
                        d[v] = d[u] + 1
                        if v in rival_ok:
                            q.append(v)
            self.rsteps[src] = d

        # van step distance to every stop (BFS backwards, tunnels count as one step)
        self.vsteps = {}
        for s in self.stops:
            d = {s: 0}
            q = deque([s])
            while q:
                u = q.popleft()
                for _, v, _ in self.van_moves[u]:      # moves are symmetric, so reverse BFS = forward BFS
                    if v not in d:
                        d[v] = d[u] + 1
                        q.append(v)
            self.vsteps[s] = d

        # OEL cost tables: cost(cell -> stop) and stop -> stop
        self.to_stop = {s: self.planner.dist_to(s) for s in self.stops}
        self.pair = {(a, b): float(self.to_stop[b][a]) for a in self.stops for b in self.stops}
        self.orders = {}
        for mask in range(self.full + 1):
            remaining = [s for s in self.stops if not mask & self.bit[s]]
            self.orders[mask] = list(itertools.permutations(remaining))

        _, self.optimal_cost = self.planner.plan(city.start, self.stops)
        self.fuel0 = fuel_factor * self.optimal_cost
        oel_route, _ = self.planner.plan(city.start, self.stops)
        self.max_turns = max_turns or 3 * len(oel_route)
        self._tour_cache = {}

    # ------------------------------------------------------------ helpers
    def melt(self, mask):
        return 0.0 if mask & self.ice_bit else float(self.city.melt_penalty)

    def deliver(self, cell, mask):
        return mask | self.bit.get(cell, 0)

    def tour(self, cell, mask):
        """(cheapest cost to deliver the rest from `cell`, next stop on that tour)."""
        key = (cell, mask)
        hit = self._tour_cache.get(key)
        if hit is not None:
            return hit
        if mask == self.full:
            return 0.0, None
        best, nxt = math.inf, None
        for order in self.orders[mask]:
            total = float(self.to_stop[order[0]][cell])
            for a, b in zip(order, order[1:]):
                total += self.pair[(a, b)]
            if total < best:
                best, nxt = total, order[0]
        self._tour_cache[key] = (best, nxt)
        return best, nxt

    def initial_state(self, rival_start):
        """State = (van, rival, mask, fuel, turn)."""
        v = self.city.start
        return (v, rival_start, self.deliver(v, 0), self.fuel0, 0)

    # ------------------------------------------------------- game rules
    def van_children(self, state):
        v, rv, mask, fuel, turn = state
        melt = self.melt(mask)
        for a, nxt, step in self.van_moves[v]:
            spend = step + melt
            if spend <= fuel:
                yield a, (nxt, rv, self.deliver(nxt, mask), fuel - spend, turn)

    def rival_options(self, state):
        rv, turn = state[1], state[4]
        if self.rival_rest and turn % self.rival_rest == self.rival_rest - 1:
            return [("WAIT", rv)]                           # rest round: the rival cannot move
        return self.rival_moves[rv]

    def rival_children(self, state):
        v, rv, mask, fuel, turn = state
        for a, nxt in self.rival_options(state):
            yield a, (v, nxt, mask, fuel, turn + 1)

    def outcome(self, state, ply_parity_van):
        """'win' / 'loss' / 'draw' / None. Checked after every move."""
        v, rv, mask, fuel, turn = state
        if mask == self.full:
            return "win"
        if v == rv:
            return "loss"
        if turn >= self.max_turns:
            return "draw"
        if ply_parity_van and not any(True for _ in self.van_children(state)):
            return "draw"                                   # stranded: no fuel for any move
        return None

    # ------------------------------------------------------- evaluation
    def features(self, state):
        v, rv, mask, fuel, turn = state
        togo, nxt = self.tour(v, mask)
        rd = self.rsteps[rv].get(v, RIVAL_CAP)
        race = 0.0
        if nxt is not None:
            race = max(-5, min(5, self.rsteps[rv].get(nxt, 99) - self.vsteps[nxt].get(v, 99)))
        near = self.rsteps[rv]
        mobility = 0
        slip_cells, slip_bad = 0, 0
        for a, cell, _ in self.van_moves[v]:
            safe = near.get(cell, 99) > 1
            mobility += safe
            if a not in ("WAIT", "JUMP"):
                slip_cells += 1
                slip_bad += near.get(cell, 99) <= 2     # rival moves next, so 2 steps = caught
        slip_risk = self.city.slip_probability * slip_bad / slip_cells if slip_cells else 0.0
        return dict(togo=-togo, delivered=float(bin(mask).count("1")), rival=float(min(rd, RIVAL_CAP)),
                    fuel=max(-50.0, min(50.0, fuel - togo)), race=float(race), mobility=float(mobility),
                    slip_risk=slip_risk)

    def evaluate(self, state, w):
        f = self.features(state)
        return sum(w[k] * f[k] for k in w)

    def terminal_value(self, result, state, plies):
        if result == "win":
            return WIN + state[3] - plies          # prefer winning sooner, with more fuel left
        if result == "loss":
            return LOSS + plies                     # prefer losing later
        return DRAW


# ---------------------------------------------------------------- searches

def minimax(game, state, depth, w, stats, van_to_move=True, plies=0):
    """Plain Minimax. Returns (value, principal variation as a list of actions)."""
    stats.nodes += 1
    result = game.outcome(state, van_to_move)
    if result is not None:
        return game.terminal_value(result, state, plies), []
    if depth == 0:
        return game.evaluate(state, w), []
    children = game.van_children(state) if van_to_move else game.rival_children(state)
    best_val, best_pv = (-math.inf if van_to_move else math.inf), []
    for action, child in children:
        val, pv = minimax(game, child, depth - 1, w, stats, not van_to_move, plies + 1)
        if (van_to_move and val > best_val) or (not van_to_move and val < best_val):
            best_val, best_pv = val, [action] + pv
    return best_val, best_pv


def alphabeta(game, state, depth, w, stats, van_to_move=True, plies=0,
              alpha=-math.inf, beta=math.inf, order=True):
    """Alpha-Beta pruning; same value and best move as Minimax, fewer nodes.
    With order=True the children are sorted by the evaluation function first."""
    stats.nodes += 1
    result = game.outcome(state, van_to_move)
    if result is not None:
        return game.terminal_value(result, state, plies), []
    if depth == 0:
        return game.evaluate(state, w), []
    children = list(game.van_children(state) if van_to_move else game.rival_children(state))
    if order and depth > 1:
        children.sort(key=lambda ac: game.evaluate(ac[1], w), reverse=van_to_move)
    best_pv = []
    if van_to_move:
        best = -math.inf
        for action, child in children:
            val, pv = alphabeta(game, child, depth - 1, w, stats, False, plies + 1, alpha, beta, order)
            if val > best:
                best, best_pv = val, [action] + pv
            alpha = max(alpha, best)
            if alpha >= beta:
                break                                       # beta cut-off: MIN will avoid this branch
        return best, best_pv
    best = math.inf
    for action, child in children:
        val, pv = alphabeta(game, child, depth - 1, w, stats, True, plies + 1, alpha, beta, order)
        if val < best:
            best, best_pv = val, [action] + pv
        beta = min(beta, best)
        if alpha >= beta:
            break                                           # alpha cut-off: MAX will avoid this branch
    return best, best_pv


# ---------------------------------------------------------------- the rival

def interceptor_move(game, state, rng=None):
    """Our interceptor: predict the van's cheapest path to its next stop and head
    for the first cell on it that the rival can reach no later than the van.
    If it is next to the van it simply steps onto it. Otherwise it chases."""
    v, rv, mask, fuel, turn = state
    moves = game.rival_options(state)
    for a, nxt in moves:
        if nxt == v:
            return a
    _, target = game.tour(v, mask)
    goal = v
    if target is not None:
        path = game.planner.path(v, target) or [v]
        for k, cell in enumerate(path[1:], start=1):
            if cell in game.rsteps and game.rsteps[rv].get(cell, 99) <= k:
                goal = cell
                break
    dist = game.rsteps
    best = min(moves, key=lambda am: (dist[am[1]].get(goal, 99), am[0] == "WAIT"))
    return best[0]


# ---------------------------------------------------------------- playing

@dataclass
class GameLog:
    result: str = ""
    turns: int = 0
    fuel_left: float = 0.0
    delivered: int = 0
    searches: int = 0
    nodes: int = 0
    slips: int = 0
    replans_slip: int = 0
    replans_rival: int = 0
    replans_horizon: int = 0
    search_time: float = 0.0
    van_path: list = field(default_factory=list)
    rival_path: list = field(default_factory=list)
    slip_cells: list = field(default_factory=list)
    states: list = field(default_factory=list)      # positions with the van to move (record=True)


def rival_start_cells(game, min_steps=6, max_steps=12):
    v = game.city.start
    return [p for p in game.rival_cells if min_steps <= game.rsteps[p].get(v, 99) <= max_steps]


def apply_slip(game, state, action, rng):
    """With probability p the van ends in a random other neighbour instead."""
    v = state[0]
    if action == "WAIT" or rng.random() >= game.city.slip_probability:
        return action, False
    others = [a for a, nxt, _ in game.van_moves[v] if a not in (action, "WAIT", "JUMP")]
    if not others:
        return action, False
    return others[rng.integers(len(others))], True


def play_game(game, seed, policy="alphabeta", depth=None, w=None, rival="interceptor",
              rival_depth=None, record=False, order=True):
    """One game. policy: 'alphabeta' | 'minimax' | 'oel' (follow the OEL route,
    ignore the rival, replan only after a slip). rival: 'interceptor' | 'alphabeta'
    (worst-case rival that searches the same tree as MIN)."""
    rng = np.random.default_rng(seed)
    depth = depth or game.city.adversary_search_depth
    rival_depth = rival_depth or game.city.adversary_search_depth
    w = w or DEFAULT_WEIGHTS
    starts = rival_start_cells(game)
    state = game.initial_state(starts[rng.integers(len(starts))])
    log = GameLog()
    if record:
        log.van_path.append(state[0])
        log.rival_path.append(state[1])
    plan, expect_rival = [], None
    result = None
    while result is None:
        # ---------------- van's turn
        if record:
            log.states.append(state)
        if not plan:
            t0 = time.perf_counter()
            stats = Stats()
            if policy == "oel":
                route, _ = game.planner.plan(state[0], [s for s in game.stops if not state[2] & game.bit[s]])
                plan = [_action_between(game, a, b) for a, b in zip(route, route[1:])]
            else:
                if policy == "minimax":
                    _, pv = minimax(game, state, depth, w, stats)
                else:
                    _, pv = alphabeta(game, state, depth, w, stats, order=order)
                plan = pv if pv else ["WAIT"]
            log.searches += 1
            log.nodes += stats.nodes
            log.search_time += time.perf_counter() - t0
        action = plan.pop(0)
        expect_rival = plan.pop(0) if (plan and policy != "oel") else None
        legal = {a: s for a, s in game.van_children(state)}
        if action not in legal:                                # e.g. not enough fuel for that move
            action = next(iter(legal), None)
            if action is None:
                result = "draw"
                break
            plan = []
        actual, slipped = apply_slip(game, state, action, rng)
        if actual not in legal:
            actual, slipped = action, False
        state = legal[actual]
        if slipped:
            log.slips += 1
            log.replans_slip += 1
            plan = []
            if record:
                log.slip_cells.append(state[0])
        if record:
            log.van_path.append(state[0])
        result = game.outcome(state, False)
        if result is not None:
            break
        # ---------------- rival's turn
        if rival == "alphabeta":
            _, rpv = alphabeta(game, state, rival_depth, w, Stats(), van_to_move=False)
            ra = rpv[0] if rpv else "WAIT"
        else:
            ra = interceptor_move(game, state, rng)
        state = dict(game.rival_children(state))[ra]
        if record:
            log.rival_path.append(state[1])
        if plan and policy != "oel" and expect_rival is not None and ra != expect_rival:
            log.replans_rival += 1                            # rival did not do what we predicted
            plan = []
        elif not plan and not slipped and policy != "oel":
            log.replans_horizon += 1                          # used up the searched plan
        result = game.outcome(state, True)
    log.result = result
    log.turns = state[4]
    log.fuel_left = state[3]
    log.delivered = bin(state[2]).count("1")
    return log


def _action_between(game, a, b):
    for act, nxt, _ in game.van_moves[a]:
        if nxt == b:
            return act
    raise ValueError(f"no move {a} -> {b}")
