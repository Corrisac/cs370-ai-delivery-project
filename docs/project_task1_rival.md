# Project Task 1: Rival Agent (draft for the report)

Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)

Code: `delivery/rival.py` (game, Minimax, Alpha-Beta, interceptor), `delivery/task1.py` (experiments),
`delivery/api.py` (the `plan(start, goals)` / `cost(a, b)` entry points the brief asks for).
Reproduce: `python run_all.py task1` (about 2 minutes). Outputs: `results/project/T1_*`.

## 1. Reusing the OEL planner

The brief asks for two functions that the rest of the project calls:

* `plan(start, goals)`: our OEL A* with the PTM heuristic on a sub-problem with those goals. It returns the route.
  Its cost is the optimal 242 on the full OEL task, as in the OEL.
* `cost(a, b)`: the cheapest travel cost between two cells. It uses a backward Dijkstra from `b`
  with terrain costs and tunnel jumps, cached per target, so every later query is a table lookup.
  Single-leg costs match `plan` exactly (for example start → stop 1 = 49 both ways).

Both take a cost map, so Task 3's risk-aware costs plug in without changing anything else.

## 2. The game (formal model)

| Element | Our choice |
|---|---|
| Board | The whole OEL city (22×22) with terrain, tunnels and the ice-cream twist. The brief's 7×7 window is only an example; the full city keeps the tunnels and all 3 stops in the game. |
| Players | Our van (MAX) and the rival (MIN). They move in turns: van, rival, van, … |
| State | (van cell, rival cell, delivered-stops mask, fuel left, round number) |
| Van moves | N/S/W/E, JUMP through a tunnel, WAIT. Fuel pays the terrain cost of the cell entered (3 for a jump, 1 for a wait), plus 1 per move while the ice cream is on board. |
| Rival moves | N/S/W/E, WAIT. No tunnels. It may not enter a delivery stop. It must WAIT every second round. |
| Start | Van at the depot (10,11). Rival on a random cell 6 to 12 steps away, chosen by the game seed. |
| Fuel | 2 × the optimal OEL cost = 484. |
| Turn limit | 3 × the length of the OEL route = 156 rounds. |
| Win / loss / draw | Win when all 3 parcels are delivered. Loss when the rival reaches the van's cell. Draw when the van runs out of fuel or the turn limit passes. |
| Slip | With probability 0.27 (our instance), the van's move goes to a random *other* neighbouring cell. The van then replans from where it ended up. |

**Rival type: interceptor (from our instance).** It does not chase the van. It predicts the van's cheapest
path to its next stop with our OEL `cost` tables. It then heads for the first cell on that path that it can reach no
later than the van. If it is next to the van, it steps onto it.

**Why the rival rests every second round.** `T1_rival_speed` plays the same 30 games at three rival speeds:

| Rival speed | Van | Win % | Draw % | Loss % |
|---|---|---|---|---|
| same as the van | OEL route, ignores rival | 0 | 0 | 100 |
| same as the van | Alpha-Beta depth 5 | 0 | 17 | 83 |
| 2/3 | OEL route | 20 | 3 | 77 |
| 2/3 | Alpha-Beta depth 5 | 20 | 27 | 53 |
| 1/2 (chosen) | OEL route | 43 | 7 | 50 |
| 1/2 (chosen) | Alpha-Beta depth 5 | 43 | 43 | 13 |

At equal speed an interceptor that knows where the van is going wins every game against the OEL route,
and nearly every game against any van. At half speed the game is open, and how the van plays decides the result.

**Search depth.** The instance gives depth 5. Our van searches 5 plies (van, rival, van, rival, van).

## 3. Minimax and Alpha-Beta

Both are written from scratch in `delivery/rival.py`. The van is MAX. In the tree the rival is MIN: the van
assumes the rival replies with the move that is worst *for the van*. That is a safe assumption, since the real
rival can only do as well as the worst case. Terminal values:

* win = +100,000 + fuel left − plies (prefers winning sooner)
* loss = −100,000 + plies (prefers losing later)
* draw = −50,000

Alpha-Beta can optionally sort the moves by the evaluation function first (move ordering).

**Following the plan between searches.** One search returns a principal variation of 3 van moves. The van plays
them without searching again, unless one of two things happens:

* a slip
* the rival does not play the reply the search predicted

Either case forces a replan. These are the "replans" counted below.

## 4. Evaluation function (our own design)

A score for a non-terminal position, from the van's view. It is a weighted sum of 7 features, all table lookups:

| Feature | Meaning | First weight | Why |
|---|---|---|---|
| togo | −(cheapest cost to finish the remaining stops), from OEL `cost` + best stop order | 1.0 | make progress |
| delivered | parcels delivered | 60 | delivering is the goal |
| rival | rival's step distance to the van, capped at 6 | 8 | keep away |
| fuel | fuel left − togo, capped at ±50 | 0.5 | don't strand the van |
| race | rival's steps to the van's next stop − van's steps | 4 | can the rival get there first? |
| mobility | van moves that do not end next to the rival | 3 | keep escape routes open |
| slip_risk | 0.27 × share of the van's neighbouring cells within 2 rival steps | −200 | a slip there means capture |

**slip_risk came from a failure.** The first version had the other six features. When we looked at how the
games were lost, **every loss had a slip in the van's last two moves**. The search treats moves as certain, so it
happily passed two cells from the rival, and one slip turned that into a capture. slip_risk puts the slip
probability into the evaluation. It is a cheap stand-in for expectiminimax, which would need chance nodes in
the tree.

**Tuning (`T1_weight_tuning`).** We used coordinate search: multiply one weight at a time by 0, 0.5, 2 or 4, and keep
the change only if wins − losses improves on 30 *tuning* games (seeds 1000–1029, separate from the test games).
Two passes.

* Only one change was kept: togo 1.0 → 0.5. On the tuning games it took losses from 8 to 4 (wins − losses from 1 to 5).
* The sweep shows which features matter:
  * togo = 0 wins **no** games, so the van never commits to delivering.
  * rival = 0 raises losses from 4 to 11.
  * race × 4 raises losses to 12, so the van becomes too timid near stops.
  * mobility × 4 cuts wins to 5.
* **On the test games the change did not hold up.** First weights: 45% wins and 20% losses. Tuned: 33% wins and 22% losses.
  The intervals overlap, so 30 tuning games were too few to separate weight vectors this close.

## 5. Results

### 5.1 Nodes searched per depth (`T1_nodes_per_depth`, 20 mid-game positions)

| Depth | Minimax | Alpha-Beta | AB + ordering | Pruned (AB / ordered) |
|---|---|---|---|---|
| 1 | 5 | 5 | 5 | 0% / 0% |
| 2 | 17 | 13 | 12 | 21% / 29% |
| 3 | 65 | 38 | 34 | 43% / 48% |
| 4 | 142 | 66 | 56 | 54% / 60% |
| **5** | **476** | **176** | **145** | **63% / 70%** |
| 6 | 1,357 | 333 | 246 | 75% / 82% |
| 7 | 5,181 | 817 | 612 | 84% / 88% |
| 8 | 11,268 | 1,405 | 994 | 88% / 91% |

Minimax and Alpha-Beta gave **the same value and the same move in 160/160 searches**.
Pruning grows with depth, from 21% at depth 2 to 88% at depth 8. Move ordering adds 3–7 points more.
The rival's forced wait every second round is why the trees are small: half of the rival plies have one child.

### 5.2 60 test games per van policy (`T1_results`, 95% Wilson intervals)

| Van policy | Win % | Draw % | Loss % | Forced replans / 100 moves |
|---|---|---|---|---|
| OEL route, ignores rival | 35 [24, 48] | 5 | **60 [47, 71]** | 27 |
| Alpha-Beta depth 1 | 7 [3, 16] | 48 | 45 [33, 58] | 17 |
| Alpha-Beta depth 3 | 23 [14, 35] | 47 | 30 [20, 43] | 28 |
| Alpha-Beta depth 5, first weights | 45 [33, 58] | 35 | **20 [12, 32]** | 44 |
| Alpha-Beta depth 5, tuned | 33 [23, 46] | 45 | 22 [13, 34] | 44 |
| Minimax depth 5, tuned | 47 [35, 59] | 33 | 20 [12, 32] | 46 |
| Alpha-Beta depth 5, no ordering, tuned | 47 [35, 59] | 33 | 20 [12, 32] | 46 |
| Alpha-Beta depth 5 vs a *searching* rival | 25 [16, 37] | 60 | 15 [8, 26] | 26 |

Findings:

* **Looking ahead makes the van much safer, but it does not win more.** Losses fall from 60% (OEL route) to 20–22%
  at depth 5, and the intervals do not overlap. Wins stay level: 33–47% at depth 5 against 35%, all intervals
  overlapping. Most games the search saves end as draws. Depth matters too: depth 1 sees only its own move and loses
  45%, depth 3 loses 30%.
* **Minimax and Alpha-Beta with the same move order played identical games** in all 60, while Alpha-Beta searched
  174 nodes per move against Minimax's 451. Pruning never changes what is played, only the cost.
* **Move ordering changes the result (33% against 47% wins) without changing the value.** When several moves share
  the best value, the order decides which one is played. That difference is within the confidence intervals.
* **The cost of caution is draws.** The searching van often burns fuel dodging, and ends with 2 of 3 parcels
  delivered (1.9–2.1 on average, against 1.6 for the OEL route).
* **A rival that searches the same tree as MIN** (worst case, depth 5) captures the van *less* often (15%) but forces
  many more draws (60%). It blocks rather than intercepts.

### 5.3 How often replanning was needed

Depth 5 tuned, per game, mean ± 95% CI:

* replans after a **slip**: 19.5 ± 1.5
* replans because the **rival did something unexpected**: 18.4 ± 3.4

Together that is a forced replan after **44 of every 100 moves**. The OEL route only replans after slips (27 per 100 moves).
Measured slips per move are 0.27 for the OEL route (it never waits) and 0.22 for the depth-5 van.
WAIT moves cannot slip, and the searching van waits more often.

### 5.4 Figures

* `T1_nodes_per_depth.png`: nodes per depth, log scale.
* `T1_results.png`: win/draw/loss per policy with 95% CIs.
* `T1_example_game.png`: a won game, with the van's route (red), the rival's route (blue) and the slip cells
  (boxed). After stop 2, the van takes tunnel T2 from (20,13) to (15,6) to come back west, rather than crossing the city.

## 6. Limitations

* Slips are handled in the evaluation (slip_risk), not in the tree. Expectiminimax would model them exactly, at about 4× the branching.
* 30 tuning games cannot separate close weight vectors. More games, or tuning on wins − losses with a CI, would be needed.
* The real rival's policy (interceptor) differs from the worst-case MIN model in the tree. This is why the van
  replans after 18 unexpected rival moves per game.
