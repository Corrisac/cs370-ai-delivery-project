# OEL Part A: Problem Modelling (draft for the report)

Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)

Instance `6a5c84de`: 22x22 grid, 96 blocked cells (obstacle density 0.196), start (depot) at (10, 11),
delivery stops (15, 1), (21, 17), (0, 1). Terrain cost of entering a cell: road 2, grass 5, mud 6, ford 7.
Assigned twists: **teleport tunnels** and **fog (partial observability)**. Third twist (ours):
**melting ice cream**.

The brief says 4-6 stops, but the generator draws 3-6 and gave us 3. We keep the generated instance
as is; all code works for any number of stops.

All numbers below come from `python run_all.py oel` (outputs in `results/oel/`).

## Twist design (our choices)

| Twist | Rule | What it changes |
|---|---|---|
| Teleport tunnels | 2 two-way tunnels, placed deterministically from the instance id: T1 (18, 2) <-> (12, 18), T2 (15, 6) <-> (20, 13). Standing on one end, the agent may jump to the other end for a fixed cost of 3. Ends are at least n/2 = 11 cells apart (Manhattan). The tunnel network is known in advance (like a metro map). | **Transition model**: adds non-local edges, so grid distance is no longer a lower bound on cost. Heuristics must account for tunnels to stay admissible. |
| Fog | The agent only observes cells within Chebyshev distance 2 (a 5x5 window). The terrain and walls of cells it has not seen are unknown; the tunnel ends are known from the start. | **State**: the agent must carry a memory of the cells revealed so far. It plans on its belief map, assuming unknown cells are free road (cheapest, so the plan stays optimistic), and replans when it sees an obstacle or a costlier terrain. |
| Melting ice cream (third twist, ours) | The parcel for stop 3 at (0, 1), the stop farthest from the depot, is ice cream. Every move or tunnel jump made while it is still in the van costs +1 extra (it is melting). | **Cost function**: the cost of a move depends on whether the ice cream is delivered yet, which the state already records. Going to the far stop early is now rewarded. On our city the cheapest *order* of stops changes from a penalty of 2 upwards; at our penalty of 1 the cost changes but the best order stays the same. The heuristic must include this penalty to stay informative and admissible. |

All settings are parameters (`fog_radius`, `tunnel_cost`, `tunnels`, `ice_cream_stop`, `melt_penalty`
in `settings.py`), so a live change at the viva is one line.

## A.1 Cost map: vectorised vs loop

The cost map stores, for each cell, the cost of stepping into it (`inf` if blocked). The vectorised version
is one NumPy lookup, `lut[grid]`, masked with `np.where(grid >= 0, ..., inf)`. The loop version visits each
cell in Python. Both give identical maps (asserted in code). Best of 5 runs:

| grid | cells | loop (ms) | vectorised (ms) | speed-up |
|---|---|---|---|---|
| our city | 484 | 0.049 | 0.008 | 6x |
| random 100x100 | 10,000 | 0.930 | 0.049 | 19x |
| random 1000x1000 | 1,000,000 | 116.7 | 6.0 | 19x |

(full table: `results/oel/A_costmap_benchmark.md`, plot: `A_costmap_benchmark.png`. Exact timings vary
between runs and machines.) On our small city both are well under a millisecond; the gap matters as
grids grow and when the cost map is rebuilt many times, such as in the 20+ random scenarios of Part C or
every time the risk costs change in the project.

## A.2 PEAS

| | Description |
|---|---|
| **Performance** | All 3 parcels delivered; total path cost (terrain cost of every cell entered + 3 per tunnel jump + 1 per move while the ice cream is undelivered) as low as possible; no move into a blocked cell or off the grid; few replans caused by fog surprises; planning time and memory within limits. |
| **Environment** | 22x22 grid city with four terrain types and blocked cells; the depot (start); 3 delivery stops, one of them for a melting ice-cream parcel; 2 teleport tunnel pairs; fog that hides everything beyond 2 cells. |
| **Actuators** | Move N, S, E or W by one cell; enter a tunnel (jump to the other end); drop off a parcel at a stop. |
| **Sensors** | Own position (GPS); a short-range scanner showing the terrain and obstacles within radius 2; a map of the tunnel network (known in advance, like a metro map); the list of delivered and undelivered parcels. |

## A.3 Environment classification

| Property | Our city | Why |
|---|---|---|
| Observable | **Partially** | Fog: the agent sees only a 5x5 window, so obstacles and terrain further away are unknown until it gets close. Without the fog twist it would be fully observable. |
| Deterministic | **Deterministic** (OEL) | A move or tunnel jump always ends in the intended cell. (The project adds slip probability 0.27, which makes it stochastic.) |
| Episodic | **Sequential** | Each move changes which cells are reachable and which parcels remain, so earlier choices affect later ones; the order of stops matters. |
| Static | **Static** (OEL) | Nothing changes while the agent decides. (The project adds a rival interceptor, which makes it dynamic.) |
| Discrete | **Discrete** | Finite grid cells, four moves plus a tunnel action, a finite set of delivered-parcel combinations. |
| Agents | **Single agent** (OEL) | Only our vehicle acts. (Multi-agent and competitive in the project, against the interceptor.) |

## A.4 Agent type

We use a **model-based, utility-based agent**.

- **Model-based**: because of the fog, the current percept (a 5x5 window) does not tell the agent where the
  walls are. It must keep an internal model: the map revealed so far, which parcels are delivered, and the
  tunnel network. Without memory it cannot know it has already tried a dead end.
- **Utility-based**: there are many routes that reach every stop (the goal), but they differ a lot in cost
  (road 2 vs ford 7, tunnels for 3). The agent has to pick the cheapest, so it maximises a utility
  (minus the total path cost) rather than just testing whether the goal is reached. A purely goal-based
  agent would be happy with any route.

### Why a simple reflex agent fails in our city

We tested a simple reflex agent with a sensible-looking rule: *"step to the free neighbour that is closest
(Manhattan) to the nearest undelivered stop, preferring cheaper terrain; deliver when standing on a stop."*
It has no memory (`delivery/reflex.py`).

From the depot (10, 11) it heads for stop 1 at (15, 1): south to row 15, then west along row 15. At (15, 3)
the cell to the west, (15, 2), is blocked, and the three free neighbours (14, 3), (16, 3) and (15, 4) are all
at distance 3 from the stop. The tie goes to (14, 3) (road, and N comes first). From (14, 3), both (15, 3)
and (14, 2) are at distance 2 with the same terrain, and the tie goes back to (15, 3). The agent bounces
**(15, 3) -> (14, 3) -> (15, 3) forever**: 15 steps, cost 61, 0 parcels delivered
(`results/oel/A_reflex_failure.png`). Since the agent is deterministic and memoryless, a repeated
(position, parcels left) pair proves it can never escape.

One might think a better tie-break would fix it (taking (14, 2) leads round the wall). It does not: we ran
the agent with **all 24 possible direction orders** for breaking ties, and it gets stuck in every one, with 0
parcels delivered (`results/oel/A_reflex_tie_breaks.md`). Depending on the order, it loops at (15, 3) with
(14, 3) or (16, 3), or already at (9, 8) <-> (9, 7) after 6 steps. The underlying problem is that the
percept alone does not say which of several equal-looking moves leads somewhere, and without memory the
agent cannot notice it is repeating itself. A model-based agent that remembers the map and plans with
search does not have this problem.

## Third twist: melting ice cream (paragraph for the instructor)

One of our parcels is ice cream, for the stop farthest from the depot, (0, 1). While it is still in the van
it melts: every move or tunnel jump made before it is delivered costs one extra unit on top of the terrain
cost. This changes the cost function, because the same move costs more or less depending on whether the
ice cream has been delivered, which the search state already tracks through the set of delivered parcels.
It can also change the best plan, because carrying the ice cream around makes every step more expensive: on our
city the best order of stops switches to ice cream first once the penalty is 2 or more. Our heuristic includes a lower bound on the
remaining melting cost so it stays admissible. The affected stop and the penalty are parameters that can be
changed at the viva.

**Status: approved by the instructor.**
