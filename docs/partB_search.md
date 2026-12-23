# OEL Part B: Search (draft for the report)

Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)

All numbers come from `python run_all.py oel` (about 35 s; tables and figures in `results/oel/B_*`).
Runtimes change a little between runs and machines; costs and node counts do not.

## B.2 Search formulation

| Element | Definition |
|---|---|
| State | `(row, col, mask)`. `mask` is a 3-bit set of delivered stops. It also tells us the load and whether the ice cream is still in the van, so the tunnel and ice-cream twists need nothing more. |
| Initial state | `(10, 11, 000)`, the depot, nothing delivered. |
| Actions | Move N/S/E/W into a free cell; `JUMP` through a tunnel when standing on a tunnel end. Entering a stop delivers its parcel. |
| Step cost | Terrain cost of the cell entered (road 2, grass 5, mud 6, ford 7), or 3 for a tunnel jump, **+1 while the ice cream (stop (0, 1)) is undelivered**. |
| Goal | `mask = 111`, all parcels delivered. |
| Size | 3,056 reachable states. |

**Fog** does not enter the search state: the agent searches this same problem on its *belief map* (seen
cells have their true cost, unseen cells are assumed to be road), and keeps the map it has revealed as its
internal model. It replans whenever it sees that its plan crosses a cell that is not what it assumed
(`delivery/fog.py`).

## B.1 Six algorithms on our city (`B_algorithms.md`, `B_routes.png`)

| Algorithm | Cost | Moves | Nodes expanded | Max nodes stored | Runtime (ms) | Peak memory (KiB) | Notes |
|---|---|---|---|---|---|---|---|
| BFS | 273 | 48 | 1,852 | 1,923 | 5.1 | 212 | Fewest moves, but ignores terrain cost: 13% more expensive |
| UCS | 242 | 51 | 2,248 | 2,292 | 8.6 | 365 | Optimal |
| DLS (limit 48) | - | - | 300,000 (cap) | 174 | 1,143.2 | 21 | Does not finish |
| IDS | - | - | 300,000 (cap) | 58 | 1,171.7 | 6 | Does not finish |
| Greedy (PTM) | 268 | 56 | 65 | 112 | 0.8 | 15 | Very fast, 11% worse |
| A* (PTM) | 242 | 51 | 1,386 | 1,563 | 13.4 | 344 | Optimal, 38% fewer expansions than UCS |

The optimal route delivers (21, 17), then uses tunnel T2 from (20, 13) to (15, 6), delivers (15, 1), and
finishes with the ice cream at (0, 1).

DLS and IDS are tree searches that only remember the current path. With about 50 moves and 2-3 useful
moves per step, the tree is far too large; see B.5 for how fast it grows.

## B.3 Our heuristic: portal-tour + melt (PTM)

**Idea.** Solve a relaxed version of our city exactly and use its cost as h. In the relaxed city there are
**no walls and every cell costs c_min = 2**, but the **tunnels and the melting rule stay**.

1. *Portal distance* L(a, b): either walk straight, w x Manhattan(a, b), or walk to a tunnel end, jump, and
   continue (possibly through the other tunnel too). Distances between the key points (stops and tunnel
   ends) are precomputed once with Floyd-Warshall, so L(pos, b) is a handful of additions.
   The per-move weight w is `c_min + 1` while the ice cream is in the van ("hot") and `c_min` after
   ("cold"); a jump weighs 3 (+1 when hot).
2. *Tour*: the van must still visit every undelivered stop, in some order. We take the cheapest order with
   a Held-Karp dynamic programme over subsets of stops (tiny for 3-6 stops, and cached), using hot weights
   for the legs before the ice-cream stop and cold weights after.

`h(state) = min over the next stop s of [ L(pos, s) + cheapest relaxed tour of the remaining stops from s ]`

**Proof of admissibility.** Take any real route from state n to the goal. Each real move enters a cell of
cost >= c_min and changes the Manhattan position by exactly 1, and each real jump costs exactly 3; the
melt of +1 is paid on exactly the same moves in both cities, because it depends only on which stops have
been delivered. So the same route, replayed in the relaxed city, costs no more than in the real city. The
relaxed city has no walls, so its optimal cost from n (which is h(n): the portal distances are exact
shortest paths in it, and Held-Karp checks every order) is at most the cost of that replayed route. Hence
h(n) <= h*(n).

**Proof of consistency.** h is the exact optimal cost-to-go of the relaxed problem, so it satisfies the
relaxed Bellman inequality h(n) <= c'(n, n') + h(n') for every relaxed step. Every real step n -> n' is
also a relaxed step, with c'(n, n') <= c(n, n'). So h(n) <= c(n, n') + h(n').

**Checked on our instance** (`delivery/checks.py`): we computed the true cost-to-go h* of all 3,056 states
by running Dijkstra backwards from the goal states, then tested h(s) <= h*(s) on every state and
h(s) <= c(s, s') + h(s') on every edge.

| Heuristic | Admissible | Consistent | Mean h/h* | A* cost | Nodes expanded | Runtime (ms) | Peak memory (KiB) |
|---|---|---|---|---|---|---|---|
| zero (= UCS) | yes | yes | 0.00 | 242 | 2,248 | 9.7 | 366 |
| B1: Manhattan x c_min to nearest stop (textbook) | **no** (62 states, up to +19) | no | 0.34 | 242 | 1,742 | 10.0 | 344 |
| B2: Manhattan x c_min to farthest stop (textbook) | **no** (62 states, up to +19) | no | 0.43 | 242 | 1,595 | 10.2 | 344 |
| B1t: tunnel-aware nearest | yes | yes | 0.27 | 242 | 1,872 | 14.7 | 344 |
| B2t: tunnel-aware farthest | yes | yes | 0.34 | 242 | 1,823 | 15.0 | 345 |
| **PTM (ours)** | yes | yes | 0.50 | 242 | 1,386 | 12.6 | 344 |

Key finding: **the textbook baselines are not admissible in our city**, because a teleport can be cheaper
than any walk. Near a tunnel end, Manhattan distance overestimates the real cost by up to 19. They still
happened to return the optimal route here, but A* without an admissibility guarantee may not. Made
tunnel-aware (B1t, B2t), they become admissible but weak. PTM is admissible, consistent, and the most
informed: 24% fewer expansions than the best admissible baseline and 38% fewer than UCS. Each PTM call is
a little more expensive (a few portal distances plus a cached tour lookup), so the wall-clock gain is
smaller than the node gain on a city this small. Peak memory is the same for most heuristics here because Python's
hash tables grow in doublings. Runtimes are medians of 3 runs.

### Ablation (Part C.4, `B_ablation.md`)

| Variant | Admissible | Consistent | Mean h/h* | Nodes expanded |
|---|---|---|---|---|
| PTM full | yes | yes | 0.50 | 1,386 |
| without tunnels | **no** | no | 0.63 | 948 |
| without melt term | yes | yes | 0.42 | 1,607 |
| without stop order (farthest stop only) | yes | **no** | 0.42 | 1,670 |
| without melt and order | yes | yes | 0.35 | 1,823 |

- The **tunnel** component is what makes PTM safe: without it h looks "stronger" and expands fewer nodes,
  but only because it overestimates near tunnels; optimality is no longer guaranteed.
- The **melt** term and the **tour** cut expansions by 14% and 17%; together, 24%.
- Dropping the tour also breaks consistency: the farthest stop can switch when a stop is delivered,
  so h drops by more than the step cost.

## B.4 A faster but inadmissible heuristic (`B_inadmissible_gap.md`, `B_inadmissible_routes.png`)

"Sum of Manhattan distances to every undelivered stop x mean terrain cost (5)". It overestimates in 2,011
of 3,056 states (mean h/h* = 1.37), because one route serves several stops at once and the mean cost is
above the cheapest.

| Heuristic | Cost | Nodes expanded | Stop order |
|---|---|---|---|
| PTM (admissible) | 242 | 1,386 | (21, 17) -> (15, 1) -> (0, 1) |
| Sum x mean (inadmissible) | **289** | **566** | (15, 1) -> (21, 17) -> (0, 1) |

It is 2.4x cheaper to search but returns a plan that is **47 more expensive (+19.4%)**: it goes to the
nearest stop (15, 1) first, jumps through T2 to serve (21, 17), and then has to jump back and cross the
west side a second time to reach the ice cream, which melts the whole way.

## B.5 IDS vs A* under a memory limit (`B_ids_memory.md`, `B_ids_memory.png`)

IDS on the full problem never finishes, so we used single-delivery sub-problems: from the depot to a cell
2, 4, ..., 16 moves away. Memory cap: 70 stored nodes. "Stored" counts every state held at once, once: frontier and
explored states for A*; the current path and its untried siblings for IDS.

| Depth | A* stored | A* expanded | A* with cap 70 | IDS stored | IDS expanded | IDS cost vs A* |
|---|---|---|---|---|---|---|
| 2 | 10 | 4 | solved | 7 | 4 | same |
| 8 | 33 | 20 | solved | 31 | 1,084 | +1 |
| 12 | 83 | 60 | **memory limit** | 47 | 36,265 | +5 |
| 16 | 85 | 63 | **memory limit** | 63 | 969,056 | +1 |

- **Memory:** IDS stores only the current path and its untried siblings, so it grows linearly, by about 4 nodes per
  move, and fits under the cap where A* does not. At these depths the gap is modest (63 against 85 at depth 16). It
  widens with the problem: 1,563 against 58 on the full problem, up to the point where IDS is cut off.
- **Time:** IDS repeats every shallower level on each iteration, and the work grows about 5x every two
  extra moves (4 -> 969,056 expansions). Extrapolating to our ~50-move route gives around 10^17
  expansions, which is why it hits the budget on the full problem.
- **Cost:** IDS finds the fewest *moves*, not the cheapest route, so it is not optimal with terrain costs.
- On the full problem, A* stores up to 1,563 nodes (`B_astar_memory_cap_full.md`): with a cap of 1,500 it
  runs out of memory. IDS would fit in about 200 nodes, but would take far too long.

## The twists in action

### Fog (`B_fog.md`, `B_fog_route.png`)

| View radius | Cost | Moves | Replans | Cells seen |
|---|---|---|---|---|
| 1 | 369 | 76 | 40 | 180 / 484 |
| **2 (ours)** | **297** | 62 | 25 | 210 |
| 3 | 267 | 56 | 19 | 264 |
| 5 | 242 | 54 | 14 | 413 |

With our radius of 2 the agent pays 23% more than with full knowledge (242), because it keeps finding walls
and expensive terrain on routes it assumed were road. From radius 5 it reaches the optimal cost.

### Melting ice cream (`B_melt_effect.md`)

| Melt penalty | Total cost | Terrain cost only | Stop order |
|---|---|---|---|
| 0 | 191 | 191 | (21, 17) -> (15, 1) -> (0, 1) |
| 1 (ours) | 242 | 191 | (21, 17) -> (15, 1) -> (0, 1) |
| 2 | 264 | 220 | **(0, 1)** -> (15, 1) -> (21, 17) |
| 3 | 286 | 220 | **(0, 1)** -> (15, 1) -> (21, 17) |

At penalty 1 the melt adds 51 to the cost (one per move until the last stop), but the best order stays the
same. From penalty 2 the planner accepts 29 more terrain cost to deliver the ice cream first. So our twist always
changes the cost, and can change the plan, but at our own penalty of 1 it does not change the order.
