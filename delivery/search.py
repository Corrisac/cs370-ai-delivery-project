"""Part B.1: BFS, UCS, DLS, IDS, Greedy best-first and A*, written from scratch.

Every function takes a problem with initial_state(), is_goal(s) and
successors(s) -> (action, next_state, step_cost), and returns a Result.

Limits (all optional):
    max_expansions  stop with outcome "expansion limit" after this many expansions
    max_stored      stop with outcome "memory limit" once more than this many nodes
                    are held at once

"Stored" counts every state once, the same way for every algorithm:
    BFS, UCS, Greedy, A*   states in the frontier or already explored
    DLS, IDS               states on the current path plus their untried siblings
"""
import heapq
import itertools
import time
from collections import deque
from dataclasses import dataclass, field


@dataclass
class Result:
    algorithm: str
    outcome: str = "failure"          # "solved", "failure", "cutoff", "expansion limit", "memory limit"
    states: list = field(default_factory=list)
    actions: list = field(default_factory=list)
    cost: float = float("nan")
    expanded: int = 0
    generated: int = 0
    max_stored: int = 0
    runtime: float = 0.0

    @property
    def solved(self):
        return self.outcome == "solved"


def _rebuild(parents, goal):
    states, actions = [goal], []
    while parents[states[-1]] is not None:
        prev, action = parents[states[-1]]
        states.append(prev)
        actions.append(action)
    return states[::-1], actions[::-1]


def _finish(res, t0, parents=None, goal=None, cost=None):
    res.runtime = time.perf_counter() - t0
    if goal is not None:
        res.outcome = "solved"
        res.states, res.actions = _rebuild(parents, goal)
        res.cost = cost
    return res


# ---------------------------------------------------------------- uninformed

def bfs(problem, max_expansions=None, max_stored=None):
    """Breadth-first graph search. Finds the route with the FEWEST MOVES,
    which is not the cheapest one when terrain costs differ."""
    t0, res = time.perf_counter(), Result("BFS")
    start = problem.initial_state()
    parents, g = {start: None}, {start: 0.0}
    if problem.is_goal(start):
        return _finish(res, t0, parents, start, 0.0)
    frontier = deque([start])
    while frontier:
        if max_expansions and res.expanded >= max_expansions:
            res.outcome = "expansion limit"
            return _finish(res, t0)
        state = frontier.popleft()
        res.expanded += 1
        for action, nxt, step in problem.successors(state):
            res.generated += 1
            if nxt not in parents:
                parents[nxt], g[nxt] = (state, action), g[state] + step
                if problem.is_goal(nxt):              # early goal test is safe for BFS
                    return _finish(res, t0, parents, nxt, g[nxt])
                frontier.append(nxt)
        res.max_stored = max(res.max_stored, len(parents))     # frontier + explored, each state once
        if max_stored and res.max_stored > max_stored:
            res.outcome = "memory limit"
            return _finish(res, t0)
    return _finish(res, t0)


def best_first(problem, priority, name, max_expansions=None, max_stored=None):
    """Graph search that always expands the frontier node with the lowest
    priority(g, state). UCS, Greedy and A* only differ in that function."""
    t0, res = time.perf_counter(), Result(name)
    start = problem.initial_state()
    tie = itertools.count()                            # FIFO among equal priorities
    best_g, parents = {start: 0.0}, {start: None}
    frontier = [(priority(0.0, start), next(tie), start)]
    closed = set()
    while frontier:
        _, _, state = heapq.heappop(frontier)
        if state in closed:                            # stale duplicate entry
            continue
        if problem.is_goal(state):                     # goal test on expansion: needed for optimality
            return _finish(res, t0, parents, state, best_g[state])
        if max_expansions and res.expanded >= max_expansions:
            res.outcome = "expansion limit"
            return _finish(res, t0)
        closed.add(state)
        res.expanded += 1
        g = best_g[state]
        for action, nxt, step in problem.successors(state):
            res.generated += 1
            new_g = g + step
            if nxt not in closed and new_g < best_g.get(nxt, float("inf")):
                best_g[nxt], parents[nxt] = new_g, (state, action)
                heapq.heappush(frontier, (priority(new_g, nxt), next(tie), nxt))
        res.max_stored = max(res.max_stored, len(best_g))      # frontier + explored, each state once
        if max_stored and res.max_stored > max_stored:
            res.outcome = "memory limit"
            return _finish(res, t0)
    return _finish(res, t0)


def ucs(problem, **limits):
    return best_first(problem, lambda g, s: g, "UCS", **limits)


def greedy(problem, h, **limits):
    return best_first(problem, lambda g, s: h(s), "Greedy", **limits)


def astar(problem, h, name="A*", **limits):
    return best_first(problem, lambda g, s: g + h(s), name, **limits)


# ------------------------------------------------------------ depth-limited

def dls(problem, limit, max_expansions=None, max_stored=None, _res=None):
    """Depth-limited DFS (tree search). Only the current path is remembered, and a
    state already on that path is skipped, so memory is O(limit x branching).
    Returns outcome "cutoff" if the limit stopped it, "failure" if no solution exists
    within any depth."""
    t0 = time.perf_counter()
    res = _res or Result(f"DLS({limit})")
    start = problem.initial_state()
    if problem.is_goal(start):
        res.outcome, res.states, res.cost = "solved", [start], 0.0
        return res
    # stack of (state, g, iterator over successors); path_actions parallels it
    children_list = list(problem.successors(start))
    stack = [(start, 0.0, iter(children_list))]
    held = [1 + len(children_list)]                    # states held by each stack level
    stored = held[0]
    res.max_stored = max(res.max_stored, stored)
    on_path, path_actions = {start}, []
    res.expanded += 1
    cutoff = False
    while stack:
        state, g, children = stack[-1]
        nxt_item = next(children, None)
        if nxt_item is None:                           # all children done: backtrack
            stack.pop()
            stored -= held.pop()
            on_path.discard(state)
            if path_actions:
                path_actions.pop()
            continue
        action, nxt, step = nxt_item
        res.generated += 1
        if nxt in on_path:
            continue
        if problem.is_goal(nxt):
            res.outcome = "solved"
            res.states = [s for s, _, _ in stack] + [nxt]
            res.actions = path_actions + [action]
            res.cost = g + step
            res.runtime += time.perf_counter() - t0
            return res
        if len(stack) >= limit:                        # would exceed the depth limit
            cutoff = True
            continue
        if max_expansions and res.expanded >= max_expansions:
            res.outcome = "expansion limit"
            res.runtime += time.perf_counter() - t0
            return res
        children_list = list(problem.successors(nxt))
        stack.append((nxt, g + step, iter(children_list)))
        on_path.add(nxt)
        path_actions.append(action)
        res.expanded += 1
        # each new level holds its successors (the state itself is already in its parent's list)
        held.append(len(children_list))
        stored += held[-1]
        res.max_stored = max(res.max_stored, stored)
        if max_stored and res.max_stored > max_stored:
            res.outcome = "memory limit"
            res.runtime += time.perf_counter() - t0
            return res
    res.outcome = "cutoff" if cutoff else "failure"
    res.runtime += time.perf_counter() - t0
    return res


def ids(problem, max_depth=500, max_expansions=None, max_stored=None):
    """Iterative deepening: DLS with limit 1, 2, 3, ... Finds the fewest-moves
    route (like BFS) with DFS-sized memory, but re-expands shallow levels."""
    res = Result("IDS")
    for limit in range(1, max_depth + 1):
        dls(problem, limit, max_expansions, max_stored, _res=res)
        if res.outcome != "cutoff":
            break
    return res
