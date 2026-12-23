# OEL Part C: Experiments (draft for the report)

Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)

## C.1 Reproducibility

| Command | What it does | Time* |
|---|---|---|
| `python run_all.py oel` | Every OEL table and figure (Parts A, B, C) | ~4 min |
| `python run_all.py viva` | Parts A and B on our city only, for a live parameter change | ~35 s |

\*On our laptop. Parameter changes go in `settings.py`; a changed run writes to `results_viva/`.

## C.2 Our city + 20 seeded scenarios

Scenario *i* is the city that the instructor's generator makes for our CMS IDs plus the extra ID
`SCENARIO-i` (`delivery/partc.py`), so anyone can regenerate it. The 20 scenarios cover grids from 20x20 to
40x40 with 3 to 6 stops and their own terrain costs (`results/oel/C_scenarios.md`). Each one keeps our
twist rules: two tunnels placed from its own instance id, ice cream on its farthest stop, tunnel cost 3 and
melt penalty +1.

Values are **mean ± 95% confidence interval** (t-distribution, n = 21 runs) from
`C_algorithms_summary.md`. "Cost / optimal" divides each path cost by the UCS optimum of the same city,
because raw costs are not comparable between cities of different sizes.

| Algorithm | Solved | Cost / optimal | Path cost | Nodes expanded | Runtime (ms) | Peak memory (KiB) |
|---|---|---|---|---|---|---|
| BFS | 21/21 | 1.163 ± 0.081 | 303 ± 61 | 9,959 ± 4,000 | 33 ± 13 | 2,174 ± 1,019 |
| UCS | 21/21 | **1.000** | 270 ± 62 | 9,636 ± 3,381 | 45 ± 17 | 2,607 ± 1,071 |
| DLS | 0/21 | - | - | 30,000 (cap) | 116 ± 3 | 24 ± 3 |
| IDS | 0/21 | - | - | 30,000 (cap) | 118 ± 4 | 6 ± 1 |
| Greedy (PTM) | 21/21 | 1.225 ± 0.087 | 323 ± 70 | 98 ± 49 | 1.3 ± 0.5 | 28 ± 13 |
| A* (PTM) | 21/21 | **1.000** | 270 ± 62 | 3,763 ± 1,621 | 44 ± 20 | 1,024 ± 500 |

(Runtimes are measured on each run and vary between machines; the other columns are deterministic.)

- **A* with PTM is always optimal** and expands **61% fewer nodes** than UCS, using about 60% less memory.
- **BFS** is 16% more expensive on average: it minimises moves, not cost.
- **Greedy** is about 35x faster than A* but 22% more expensive on average.
- **DLS and IDS** use the least memory (a single path) but never finish within the 30,000-expansion cap;
  Part B.5 shows their work grows about 5x every two extra moves.
- Per-node, A* with PTM costs a little more time than UCS (each h call does a few distance lookups), so its
  wall-clock time is similar to UCS on these small cities even though it expands far fewer nodes.

## Heuristics over all 21 cities (`C_heuristics_summary.md`, `C_heuristics_ci.png`)

| Heuristic | Optimal | Cost / optimal | Nodes expanded | Runtime (ms) | Peak memory (KiB) |
|---|---|---|---|---|---|
| zero (= UCS) | 21/21 | 1.000 | 9,636 ± 3,381 | 47 ± 17 | 2,616 ± 1,073 |
| B1 textbook, nearest stop | **16/21** | 1.004 ± 0.004 | 7,554 ± 2,820 | 54 ± 22 | 1,910 ± 735 |
| B2 textbook, farthest stop | **16/21** | 1.003 ± 0.004 | 5,958 ± 2,301 | 40 ± 16 | 1,572 ± 637 |
| B1t tunnel-aware nearest | 21/21 | 1.000 | 7,646 ± 2,811 | 85 ± 32 | 1,939 ± 734 |
| B2t tunnel-aware farthest | 21/21 | 1.000 | 6,337 ± 2,409 | 68 ± 26 | 1,674 ± 668 |
| **PTM (ours)** | 21/21 | 1.000 | 3,763 ± 1,621 | 46 ± 20 | 1,024 ± 500 |

The textbook baselines overestimate near tunnels, and in **5 of 21 cities A* with them returns a route
that is not optimal** (up to 3% more expensive). Our heuristic is optimal in every city, expands 41% fewer nodes than
the best admissible baseline (B2t), and is also faster and uses 39% less memory.

## C.4 Ablation over all 21 cities (`C_ablation_summary.md`, `C_ablation_ci.png`)

| Variant | Optimal | Cost / optimal | Nodes expanded |
|---|---|---|---|
| PTM full | 21/21 | 1.000 | 3,763 ± 1,621 |
| without tunnels | **13/21** | 1.020 ± 0.027 | 3,381 ± 1,441 |
| without melt term | 21/21 | 1.000 | 4,474 ± 1,843 |
| without stop order | **20/21** | 1.001 ± 0.001 | 5,568 ± 2,194 |
| without melt and order | 21/21 | 1.000 | 6,337 ± 2,409 |

- **Tunnel term:** it keeps the heuristic admissible. Without it, A* expands 10% fewer nodes but returns a
  non-optimal route in 8 of 21 cities, in the worst case 27% more expensive.
- **Melt term:** worth 16% fewer expansions, with no loss of optimality.
- **Stop order (tour):** the largest single gain, 32% fewer expansions. Without it the heuristic is still
  admissible but **not consistent**, and in one city our A* (which never re-opens closed states, so it
  relies on consistency) returned a slightly worse route. This is a nice example of why consistency
  matters, not just admissibility.

## C.3 Route figures

- `B_routes.png`: A*, BFS and Greedy on our city.
- `B_inadmissible_routes.png`: A* with our heuristic vs the inadmissible one.
- `B_fog_route.png`: route walked under fog vs the full-knowledge route.
- `A_reflex_failure.png`: the simple reflex agent stuck in a loop.
