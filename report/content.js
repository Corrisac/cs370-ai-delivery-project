// Text of the semester project report. Every number comes from results/project/* (python run_all.py project)
// or from the docs/project_task*.md write-ups, which quote the same files.
const F = "results/project/";

module.exports = {
  stamp: "Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)",
  title: "Smart City Delivery Control Tower: Adversarial Search, Constraint Scheduling, Bayesian Delay Risk and an LLM Dispatcher on One City",
  authors: [["Syed Muhammad Ali Jawwad", "510557"], ["Muhammad Aashir Aslam", "506616"], ["Ameer Usman", "509042"]],
  affiliation: "CS-370 Artificial Intelligence — Semester Project — instance 6a5c84de",
  abstract:
    "We extend our Open Ended Lab (OEL) delivery agent into a small delivery company on the same 22×22 city. " +
    "Four parts share one route planner, A* with our admissible portal-tour-and-melt heuristic. (1) A van plays " +
    "against an interceptor rival with depth-5 Alpha-Beta search and a seven-feature evaluation function. (2) A " +
    "constraint-satisfaction scheduler assigns 53 parcels a day to five vans, solved by backtracking with MRV and " +
    "forward checking, and a 128-parcel stress day by min-conflicts. (3) A seven-node Bayesian network, learned by " +
    "counting 10,000 simulator runs and queried exactly and by our own rejection sampling, turns delay " +
    "probabilities into risk-aware travel costs. (4) A daily control-tower simulation with three disruptions is " +
    "driven by an LLM dispatcher that calls four tools through an argument check. Lookahead cut the van’s " +
    "losses from 60% to 20% of 60 games, mostly by turning them into draws. CSP scheduling raised the on-time rate from 0.589 to 0.672 over 40 paired days (p < 0.001); risk-aware costs added no significant gain, most likely because every trip starts in the riskiest zone. " +
    "The LLM chose the right tool in all tests, but with its first prompt it silently assumed missing conditions " +
    "and understated a delay risk by 42%.",
  keywords: "adversarial search, alpha-beta pruning, constraint satisfaction, min-conflicts, Bayesian networks, " +
    "rejection sampling, LLM tool calling, delivery logistics",

  body: [
    // ------------------------------------------------------------------ I
    { h1: "Introduction" },
    { p: "In the OEL we modelled one delivery van in a grid city and planned its routes with informed search [1]. In " +
      "this project the same city becomes a small delivery company. The system must compete with a rival, schedule " +
      "several vans, estimate the risk of delays and answer plain-language requests. The OEL planner is the core: " +
      "every new part calls it through two functions, `plan(start, goals)` and `cost(a, b)`." },
    { p: "Our instance comes from `oel_instance.py --project` with the three CMS IDs. The city is a 22×22 grid " +
      "with 96 blocked cells and four terrains (road 2, grass 5, mud 6, ford 7). The depot is at (10, 11) and the " +
      "stops at (15, 1), (21, 17) and (0, 1). The OEL twists are two teleport tunnels and fog, which were assigned, " +
      "and our own third twist, *melting ice cream*: the parcel for the farthest stop, (0, 1), adds 1 to every move " +
      "while it is on board. The instructor approved this twist. The project settings are 5 vans of capacity 7, " +
      "53 parcels a day (128 in the stress test), 10 time slots, 1 charging bay, slip probability 0.27, an " +
      "interceptor rival searched to depth 5, the extra risk causes *public event* and *vehicle condition*, risk " +
      "factor λ = 1.2, and three disruptions: a swarm of 3 rivals in slot 2, the breakdown of van 1 in slot 4 " +
      "and 6 rush parcels in slot 7. The generator gave 3 stops where the brief mentions 4–6; we kept the " +
      "generated instance, and all code works for any number of stops." },
    { p: "Fig. 1 shows how the parts connect. Section II gives the formal models, Section III the implementation, " +
      "Section IV the results with 95% confidence intervals, Section V the ethics discussion and Section VI the " +
      "limitations. One command, `python run_all.py project`, reproduces every table and figure, and every output " +
      "carries the group stamp." },
    { fig: { file: "report/figures/system.png", caption: "System overview. Every task calls the reused OEL planner; " +
      "the control tower combines Tasks 1–3, and the dispatcher and dashboard sit on top of it." } },

    // ------------------------------------------------------------------ II
    { h1: "Formal Models" },
    { h2: "The City, the Agent and the Reused Planner" },
    { p: "Table I gives PEAS for the control tower. The environment is partially observable (fog in the OEL; in the " +
      "project the true travel-time mechanism is hidden from the planner), stochastic (slips, travel times), " +
      "sequential, dynamic (rivals move), discrete and multi-agent with a competing rival." },
    { table: { caption: "PEAS of the control tower", cols: [1.1, 4.2], align: ["l", "l"], rows: [
      ["Performance", "on-time delivery rate, total route cost, rival interceptions, parcels left undelivered"],
      ["Environment", "22×22 city, 4 terrains, 2 tunnels (shut in slots 0, 3, 6, 9), depot with 1 charging bay, 53 parcels a day with time windows and classes, weather, rush hour, events, interceptor rivals, 3 disruptions"],
      ["Actuators", "assign each parcel a van and a slot; move vans (N, S, E, W, tunnel jump, wait); charge; reschedule; call a tool for a user request"],
      ["Sensors", "van cells, batteries and loads, delivered parcels, slot conditions (weather, rush hour, events), rival cells, disruption alerts, the user’s text"],
    ], head: ["", "Description"] } },
    { p: "**Planner.** A* [2] uses our OEL heuristic PTM (portal tour plus melt). It solves a relaxed city exactly: no " +
      "walls and every cell costs the minimum terrain cost 2, but the tunnels and the melt penalty stay. Portal " +
      "distances between key points are precomputed with Floyd–Warshall, and the cheapest order of the " +
      "remaining stops comes from a Held–Karp dynamic programme [6]. Every real route costs at least as much " +
      "in the relaxed city, so PTM is admissible; it is also consistent. On the OEL task A* with PTM returns the " +
      "optimal cost 242 with 38% fewer expansions than uniform-cost search. `plan(start, goals)` runs this A* on a " +
      "sub-problem. `cost(a, b)` runs a backward Dijkstra from `b` once, with terrain costs and tunnel jumps, and " +
      "caches it, so later queries are table lookups; single legs agree with `plan` (start to stop 1 costs 49 both " +
      "ways). Both take a cost map, so risk-aware costs plug in unchanged." },

    { h2: "Task 1: The Rival Game" },
    { p: "The brief suggests a 7×7 window; we play on the whole city so that the tunnels and all three stops " +
      "stay in the game. Table II gives the model." },
    { table: { caption: "The rival game", cols: [1.1, 4.2], align: ["l", "l"], head: ["Element", "Definition"], rows: [
      ["Players", "our van (MAX) and the rival (MIN), alternating: van, rival, van, …"],
      ["State", "(van cell, rival cell, delivered-stops mask, fuel left, round)"],
      ["Van moves", "N, S, W, E, tunnel jump, wait; fuel pays the terrain cost (3 per jump, 1 per wait), +1 per move while the ice cream is on board"],
      ["Rival moves", "N, S, W, E, wait; no tunnels, no delivery stops; must wait every second round"],
      ["Start", "van at the depot; rival on a random cell 6–12 steps away (from the game seed)"],
      ["Limits", "fuel 484 (2× the optimal OEL cost); 156 rounds (3× the OEL route length)"],
      ["Outcome", "win: all 3 parcels delivered; loss: the rival reaches the van’s cell; draw: fuel or rounds run out"],
      ["Slip", "with p = 0.27 the van ends on a random other neighbour and replans"],
    ] } },
    { p: "**Rival policy (interceptor).** The rival predicts the van’s cheapest path to its next stop from the " +
      "OEL `cost` tables and heads for the first cell on it that it can reach no later than the van; when adjacent " +
      "it steps onto the van. At equal speed it won every game against the plain OEL route, so it waits every " +
      "second round: in 30 games this left the OEL route 43% wins and Alpha-Beta 43% wins with only 13% losses, an " +
      "open game in which the van’s play decides the result." },

    { h2: "Task 2: Fleet Scheduling as a CSP" },
    { p: "Each parcel *p* has one variable *X*ₚ = (vehicle, slot) with 5×10 = 50 values, and each van *v* " +
      "a charging-slot variable *C*ᵥ with 10 values: 58 variables on a daily day and 133 in the stress test. " +
      "In each slot a van makes one trip: it loads at the depot, delivers that slot’s parcels in the cheapest " +
      "order and returns. Parcels are generated from a seed of the instance id, the day and the count: a random " +
      "reachable cell, 15% hazmat, 15% cold-chain, and a random 3-slot window. Van 2 carries cold-chain, van 3 " +
      "hazmat, van 4 both. Our settings are a trip budget of 200 (the farthest cell is a 188 round trip, so any " +
      "parcel fits in any slot) and a battery of 500 per charge, calibrated so that the stress day is neither " +
      "impossible (≤ 450) nor trivial (≥ 600). Table III lists the constraints." },
    { table: { caption: "CSP constraints", cols: [0.35, 1.25, 3.6], align: ["c", "l", "l"], head: ["", "Rule", "Formal statement"], rows: [
      ["(a)", "time window", "slot(*X*ₚ) ∈ [*e*ₚ, *l*ₚ]"],
      ["(b)", "capability", "class(*p*) = standard or class(*p*) ∈ caps(vehicle(*X*ₚ))"],
      ["(c)", "capacity", "|{*p* : *X*ₚ = (*v*, *t*)}| ≤ 7"],
      ["(d)", "travel time", "tour(*v*, *t*) ≤ 200 with the OEL `cost(a, b)`; Σ tour before *C*ᵥ ≤ 500 and after *C*ᵥ ≤ 500"],
      ["(e)", "depot", "no trip of *v* in slot *C*ᵥ; at most 1 van charges per slot"],
      ["(f)", "tunnel maintenance (our tunnel twist)", "in slots 0, 3, 6, 9 tours are costed without tunnels"],
    ] } },
    { p: "Tours have at most 7 stops, so each is solved exactly with Held–Karp and cached. Because the costs " +
      "are shortest-path costs they obey the triangle inequality, adding a parcel never makes a trip cheaper, and " +
      "(c) and (d) are monotone. This is what makes forward checking sound. Rule (f) matters: with the tunnels " +
      "shut, 27 instead of 17 reachable cells need a round trip above 150." },

    { h2: "Task 3: The Delay-Risk Network" },
    { p: "The network has the four causes the brief names, our two extra causes and a *zone* node that ties risk to " +
      "places: centre (rows and columns 5–16), north, south and east-west (Fig. 2). Weather has two paths to " +
      "delay, through congestion and directly (a storm slows a van on an empty road). Vehicle condition and " +
      "congestion are independent parents of delay, the v-structure that produces explaining away [7], [8]." },
    { fig: { file: F + "T3_network.png", width: 300, caption: "Bayesian network: 7 nodes and 8 edges. Orange " +
      "nodes are the two extra causes of our instance." } },
    { p: "The tables are learned from a simulator that the network never sees. One run is one van crossing a random " +
      "reachable cell. Congestion comes from a numeric traffic score (zone base, rush hour, weather, event and " +
      "Gaussian noise, cut at 1.2 and 2.4), and the trip is late if its travel time exceeds 1.6× normal. The " +
      "conditional tables are therefore not written into the simulator; they must be learned. We ran it 10,000 " +
      "times (25% late) and counted with add-one smoothing:" },
    { eq: "P(X = x | U = u) = (N(x, u) + 1) / (N(u) + |X|)" },
    { p: "Smoothing keeps rare parent combinations away from hard 0 or 1 (“storm, worn van, low congestion” " +
      "occurred only 58 times). For planning, each cell’s cost *c* becomes" },
    { eq: "c′ = c · (1 + λ · P(delay = yes | zone(cell), evidence)),   λ = 1.2" },
    { p: "Tunnel jumps keep their cost of 3. Every *c*′ ≥ *c*, so PTM stays admissible on the new map." },

    { h2: "Task 4: Control Tower and Dispatcher" },
    { p: "One simulated day has 53 parcels, 10 slots and 5 vans. The day is scheduled; in each slot every loaded van " +
      "drives one trip cell by cell, in lockstep with the other vans and the rivals; a cell’s travel time is its " +
      "terrain cost times a hidden world multiplier, and a trip longer than the 240-unit slot spills into the next one. Slips (0.27) make the van replan from where it landed. Rivals move at half speed, hold a caught van for 30 units and then rest 20 steps at a far den; the swarm of slot 2 stays two slots. A van starts a trip only if its battery covers the planned tour; otherwise its parcels move to its next slots with free capacity. If slips empty the battery on the road, the van waits 60 units for a swap. Each disruption triggers a reschedule of every undelivered parcel, with the energy each van has left. On time means no later than the window first " +
      "promised to the customer. C0 schedules greedily with the OEL planner only, C1 adds the CSP and C2 adds " +
      "risk-aware costs. Each day draws its world from the day number, so on the same day all three configurations " +
      "face the same weather, events, cell delays and rival dens, and the *n*-th move of a van in a slot meets the same slip draw. The brief asks for at least 10 days; single days differ a lot, so we ran 40." },
    { table: { caption: "Dispatcher tools", cols: [1.6, 2.0, 1.6], align: ["l", "l", "l"], head: ["Tool", "Does", "Calls"], rows: [
      ["plan_route(stops, first_stop, risk_aware, weather, rush_hour, event_zone)", "route from the depot through stops", "OEL A* + PTM, Task 3 costs"],
      ["simulate(day, config)", "one simulated day", "control tower"],
      ["reschedule(event, slot, vehicle, parcels)", "re-solve the current day’s plan after a disruption", "Task 2 CSP"],
      ["query_risk(zone, weather, rush_hour, public_event, vehicle_worn)", "P(delay) and cost multiplier", "Task 3 exact inference"],
    ] } },

    // ------------------------------------------------------------------ III
    { h1: "Implementation" },
    { p: "Everything is Python. Minimax, Alpha-Beta, A*, backtracking with MRV and forward checking, min-conflicts, " +
      "Held–Karp and rejection sampling are written from scratch; pgmpy [9] is used only to build the network " +
      "and for exact variable elimination, as the brief allows." },
    { h2: "Adversarial Search and the Evaluation Function" },
    { p: "Minimax and Alpha-Beta [3] search 5 plies (van, rival, van, rival, van). The rival is MIN, the worst case " +
      "for the van, which is safe because the real rival can do no better. Terminal values are +100,000 + fuel − " +
      "plies for a win, −100,000 + plies for a loss and −50,000 for a draw. Alpha-Beta can sort moves by the " +
      "evaluation first. The van plays the principal variation (3 own moves) and replans only after a slip or when " +
      "the rival does not play the predicted reply. Table V gives our evaluation function, a weighted sum of seven " +
      "table-lookup features." },
    { table: { caption: "Evaluation function", cols: [0.9, 3.2, 0.7], align: ["l", "l", "c"], head: ["Feature", "Meaning", "Weight"], rows: [
      ["togo", "− cheapest cost to finish the remaining stops", "1.0"],
      ["delivered", "parcels delivered", "60"],
      ["rival", "rival’s steps to the van, capped at 6", "8"],
      ["fuel", "fuel left − togo, capped at ±50", "0.5"],
      ["race", "rival’s steps to the van’s next stop − van’s steps", "4"],
      ["mobility", "van moves that do not end next to the rival", "3"],
      ["slip_risk", "0.27 × share of neighbours within 2 rival steps", "−200"],
    ] } },
    { p: "**slip_risk came from a failure.** With the first six features, every lost game had a slip in the " +
      "van’s last two moves: the search treats moves as certain and passed two cells from the rival, and one " +
      "slip made that a capture. slip_risk puts the slip probability into the evaluation, a cheap stand-in for " +
      "expectiminimax chance nodes. **Tuning** used coordinate search: each weight multiplied by 0, 0.5, 2 or 4, " +
      "kept only if wins − losses improved on 30 separate tuning games (seeds 1000–1029), two passes. Only " +
      "togo 1.0 → 0.5 was kept (tuning losses 8 → 4). The sweep showed what matters: togo = 0 wins no game, " +
      "rival = 0 raises losses from 4 to 11, and race × 4 makes the van too timid near stops." },
    { h2: "CSP Solvers" },
    { p: "Backtracking chooses the variable with the fewest remaining values (MRV [4]), breaking ties toward " +
      "charging variables and special parcels, and tries values cheapest first by the extra tour cost. Forward " +
      "checking re-tests the values the assignment could break (same van’s trips and battery, its charging " +
      "slot, other vans charging in that slot) and backs up as soon as a domain is empty. Min-conflicts [5] starts " +
      "from a greedy assignment, repeatedly gives a random conflicted variable its least-conflicting value " +
      "(random value with probability 0.05) and rechecks only what a move touched. Its first version counted every " +
      "broken constraint as 1; all parcels of an over-battery van then looked equally bad and the search stalled at " +
      "133 conflicts for 5,000 steps. Counting the battery overrun as a graded amount fixed it. An independent " +
      "checker re-tests all six constraints on every schedule a solver returns." },
    { h2: "Learning, Inference and Risk-Aware Costs" },
    { p: "`count_cpts` fills every table by counting the simulator log. `rejection_sampling` draws full samples " +
      "parent-first by inverse CDF on each column (vectorised with NumPy), drops those that disagree with the " +
      "evidence and counts the query among the rest. `risk_cost_map` turns the zone probabilities for a slot’s " +
      "evidence into the cost map that the unchanged planner uses." },
    { h2: "Control Tower, Dispatcher and Dashboard" },
    { p: "`ControlTower.run_day` implements the loop of Section II-E. Reschedules solve a sub-problem of the remaining " +
      "parcels from the current slot; of the 320 CSP schedules in the 40-day runs (start of day and 3 disruptions, C1 and C2), backtracking with MRV and forward checking solved 314 and min-conflicts 2. For 4 reschedules no solver found a valid plan; the tower then uses min-conflicts’ best attempt, and vans that lack energy wait as described above. The dispatcher sends the four " +
      "tool schemas to Groq’s `openai/gpt-oss-120b` [11] at temperature 0. Before any tool runs, " +
      "`Toolbox.validate` checks that the tool exists, that there are no unknown or missing parameters, the types " +
      "and enum values, and the meaning: stops 1–3, vans 0–4, slots 0–9, days 0–99, first_stop " +
      "among the stops and 1–20 rush parcels. A failed check is not executed; the errors go back to the model, " +
      "which may retry (at most 4 rounds, then it must answer in words), and every call is logged. A keyword-rule dispatcher is the offline " +
      "fallback. Several API keys are read from a git-ignored file and calls alternate between them to stay inside " +
      "the free tier’s limits. A Streamlit dashboard replays any day on an animated map (vans, rivals, slips, " +
      "drops, catches), shows the schedule grid, the risk per zone, a Task 1 game, the dispatcher with its checked " +
      "arguments, and the evidence tables; every screen carries the stamp (Fig. 3)." },
    { fig: { file: "report/figures/dashboard.png", caption: "Dashboard, live map of day 0 under C2 during slot 3: " +
      "van 3’s trail with its slips (triangles), drops (dots) and rival catches (red diamonds); van 1 is back at the " +
      "depot. The red area is the rival swarm, and the faded tunnels are shut for maintenance." } },
    { h2: "Reproducibility and Checks" },
    { p: "`python run_all.py project` rebuilds every result in about 9 minutes (Task 1 about 2 min, Task 2 about " +
      "5 min, Task 3 10 s, Task 4 2 min); `run_all.py task1` \u2026 `task4` run one task. All randomness is seeded " +
      "from the instance id and the day or game number, so reruns give identical tables. At the viva, any changed setting (a terrain cost, a stop, the fleet size, λ, a disruption) goes into one dictionary in `settings.py`, which every task, the planner and the dashboard read; impossible values are rejected with a message. Three checks guard the results: an independent checker re-tests every returned schedule against all " +
      "six constraints (all solved schedules passed); Minimax and Alpha-Beta are compared move by move; and the " +
      "replay recording was checked not to change a simulated day\u2019s results." },

    // ------------------------------------------------------------------ IV
    { h1: "Results" },
    { h2: "Task 1: Rival Agent" },
    { p: "Table VI counts nodes over 20 mid-game positions. Minimax and Alpha-Beta returned the same value and move in " +
      "all 160 searches. Pruning grows with depth from 21% to 88%, and move ordering adds 3–7 points. The " +
      "rival’s forced wait keeps trees small: half of its plies have one child." },
    { table: { caption: "Mean nodes searched per move", cols: [0.6, 1, 1, 1.1, 1.3], head: ["Depth", "Minimax", "Alpha-Beta", "AB + order", "Pruned"], rows: [
      ["1", "5", "5", "5", "0% / 0%"], ["2", "17", "13", "12", "21% / 29%"], ["3", "65", "38", "34", "43% / 48%"],
      ["4", "142", "66", "56", "54% / 60%"], ["**5**", "**476**", "**176**", "**145**", "**63% / 70%**"],
      ["6", "1,357", "333", "246", "75% / 82%"], ["7", "5,181", "817", "612", "84% / 88%"], ["8", "11,268", "1,405", "994", "88% / 91%"],
    ], note: "Pruned: share of Minimax nodes saved by Alpha-Beta / by Alpha-Beta with move ordering." } },
    { table: { caption: "60 test games per van policy (95% Wilson intervals [10])", cols: [2.2, 1.05, 0.55, 1.05, 0.75],
      align: ["l", "c", "c", "c", "c"], head: ["Van policy", "Win %", "Draw %", "Loss %", "Replans /100"], rows: [
      ["OEL route, ignores rival", "35 [24, 48]", "5", "**60** [47, 71]", "27"],
      ["Alpha-Beta d = 1", "7 [3, 16]", "48", "45 [33, 58]", "17"],
      ["Alpha-Beta d = 3", "23 [14, 35]", "47", "30 [20, 43]", "28"],
      ["Alpha-Beta d = 5, first weights", "45 [33, 58]", "35", "**20** [12, 32]", "44"],
      ["Alpha-Beta d = 5, tuned", "33 [23, 46]", "45", "22 [13, 34]", "44"],
      ["Minimax d = 5, tuned", "47 [35, 59]", "33", "20 [12, 32]", "46"],
      ["AB d = 5, no ordering, tuned", "47 [35, 59]", "33", "20 [12, 32]", "46"],
      ["AB d = 5 vs a searching rival", "25 [16, 37]", "60", "15 [8, 26]", "26"],
    ] } },
    { p: "**Looking ahead makes the van much safer, but it does not win more** (Table VII, Fig. 4). Losses fall from 60% for the OEL route to 20–22% at depth 5, and the intervals do not overlap; depth 1 loses 45% and depth 3 30%. Wins stay level (33–47% at depth 5 against 35%, all intervals overlapping): most games the search saves end as draws. Minimax and " +
      "Alpha-Beta with the same move order played identical games while Alpha-Beta searched 174 nodes per move " +
      "against 451. Move ordering changed wins from 33% to 47% without changing any value, because it decides " +
      "which of several equally good moves is played. The tuned weights did not beat the first ones on the test " +
      "games (33% against 45% wins), so 30 tuning games were too few to separate weight vectors this close. The " +
      "price of caution is draws: the searching van burns fuel dodging. **Replanning:** at depth 5 the van " +
      "replanned 19.5 ± 1.5 times per game after slips and 18.4 ± 3.4 times after an unexpected rival " +
      "move, 44 forced replans per 100 moves, against 27 (slips only) for the OEL route; Fig. 5 shows a won game." },
    { fig: { file: F + "T1_results.png", caption: "Win, draw and loss rates of each van policy over 60 games with " +
      "95% confidence intervals." } },
    { fig: { file: F + "T1_example_game.png", width: 270, caption: "A won game (seed 1): our van (red) with its " +
      "16 slips boxed, and the interceptor (blue). After stop 2 the van takes tunnel T2 from (20, 13) to (15, 6) " +
      "to come back west instead of crossing the city." } },

    { h2: "Task 2: Fleet Scheduling" },
    { table: { caption: "Solvers over 10 days of each size (mean ± 95% CI)", cols: [0.55, 1.5, 0.62, 1.25, 1.0, 0.72],
      align: ["l", "l", "c", "c", "c", "c"], head: ["Day", "Method", "Solved", "Assignments", "Time (s)", "Cost"], rows: [
      ["daily", "BT plain", "10/10", "250 ± 12", "0.009", "3,189"],
      ["daily", "BT + MRV", "10/10", "112 ± 13", "0.031", "2,374"],
      ["daily", "BT + FC", "10/10", "58 ± 0", "0.036", "2,543"],
      ["daily", "**BT + MRV + FC**", "10/10", "**58 ± 0**", "0.048", "**2,284**"],
      ["daily", "min-conflicts", "10/10", "18 ± 16", "0.018", "3,328"],
      ["stress", "BT plain", "0/10", "20,000 (limit)", "0.26", "–"],
      ["stress", "BT + MRV", "0/10", "20,000 (limit)", "0.23", "–"],
      ["stress", "BT + FC", "0/10", "20,000 (limit)", "15.6 ± 7.2", "–"],
      ["stress", "BT + MRV + FC", "1/10", "18,531 ± 3,323", "11.1 ± 3.5", "3,982"],
      ["stress", "**min-conflicts**", "**10/10**", "**2,972 ± 3,183**", "**4.4 ± 4.3**", "4,599"],
    ], note: "Daily: 53 parcels; stress: 128. Assignments: values tried by backtracking, reassignments by min-conflicts. Cost: total route cost of the solved schedules." } },
    { fig: { file: F + "T2_schedule_daily.png", caption: "Day 0 schedule from backtracking with MRV and forward " +
      "checking: parcels and tour cost per trip, charging slots, and the tunnel-maintenance slots (*) where trips " +
      "must be costed without tunnels." } },
    { p: "**Daily instance: backtracking with MRV and forward checking.** Forward checking never had to back up: 58 " +
      "assignments for 58 variables on all 10 days (Fig. 6 shows day 0). It also gives better schedules, 14.5 trips and cost 2,284 " +
      "against 25.5 trips and 3,328 for min-conflicts, because value ordering puts each parcel where it adds " +
      "least, while min-conflicts stops at the first schedule without conflicts. **Stress instance: min-conflicts.** " +
      "It solved all 10 days in 4.4 s on average (Fig. 7), while backtracking solved 1 of 10 within 20,000 assignments. With " +
      "128 parcels and a tight battery an early choice (a charging slot, which van takes a far parcel) can doom " +
      "the search many levels down; forward checking looks one step ahead, so backtracking spends its budget " +
      "reordering the bottom of a hopeless subtree, whereas min-conflicts repairs any variable at any time. Forward " +
      "checking is also the expensive part there (16 s against 0.3 s for plain backtracking) because every " +
      "assignment re-tests many values with exact tours." },
    { fig: { file: F + "T2_min_conflicts.png", width: 300, caption: "Conflicted variables per min-conflicts step " +
      "on day 0. The daily day is repaired in about 25 steps; the stress day climbs out of several plateaus and " +
      "reaches zero after about 1,900 steps." } },

    { h2: "Task 3: Delay Risk" },
    { p: "Where the simulator has a direct probability, counting recovers it closely (Table IX). Table X gives the " +
      "full delay table; the 48-row congestion table is in the Appendix, and every row with its count is in " +
      "`T3_cpts.csv`." },
    { table: { caption: "Root and event tables: learned vs. true", cols: [2.2, 1, 1], head: ["Probability", "Learned", "True"], align: ["l", "c", "c"], rows: [
      ["P(weather = clear / rain / storm)", ".596 / .305 / .100", ".60 / .30 / .10"],
      ["P(rush hour = yes)", ".292", ".30"],
      ["P(vehicle = worn)", ".205", ".20"],
      ["P(event | centre / south)", ".244 / .101", ".25 / .10"],
      ["P(event | north / east-west)", ".046 / .052", ".05 / .05"],
    ] } },
    { table: { caption: "P(delay = yes | congestion, weather, vehicle)", cols: [1.1, 0.9, 0.9, 1.3], align: ["l", "c", "c", "c"], head: ["Congestion, weather", "good van", "worn van", "runs (good / worn)"], rows: [
      ["low, clear", ".007", ".107", "3,332 / 818"], ["low, rain", ".018", ".220", "1,237 / 335"], ["low, storm", ".155", ".983", "198 / 58"],
      ["medium, clear", ".053", ".960", "1,170 / 301"], ["medium, rain", ".145", ".996", "853 / 246"], ["medium, storm", ".998", ".990", "415 / 102"],
      ["high, clear", ".996", ".984", "273 / 62"], ["high, rain", ".997", ".988", "291 / 84"], ["high, storm", ".995", ".978", "182 / 43"],
    ] } },
    { table: { caption: "Exact inference (variable elimination)", cols: [0.4, 2.6, 1.1], align: ["c", "l", "c"], head: ["", "Question (evidence)", "Answer"], rows: [
      ["Q1", "delay on a rainy rush-hour trip?", "P(delay) = **0.468**"],
      ["Q2", "delay in the centre during a public event?", "P(delay) = **0.718**"],
      ["Q3", "centre jammed outside rush hour: is there an event?", "P(event) = **0.917**"],
      ["Q4a", "is the van worn, given delay = yes?", "0.418 (prior 0.205)"],
      ["Q4b", "… given delay = yes and congestion = high?", "**0.203**"],
      ["Q5", "storm, worn van, centre, rush hour", "P(delay) = **0.980**"],
    ], note: "No evidence: P(delay) = 0.25. Prior P(event | centre) = 0.24." } },
    { p: "**Q4 shows explaining away.** A late delivery doubles the belief that the van is worn (0.205 → 0.418), " +
      "because a worn van is one way to be late. Learning that the road was jammed explains the delay, and the " +
      "belief falls back to the prior (0.203), although nothing about the van was observed. A dispatcher should not " +
      "send a van to the workshop for being late on a jammed day." },
    { table: { caption: "Rejection sampling vs. exact (mean absolute error)", cols: [0.5, 0.7, 1.25, 0.95, 0.95], head: ["", "Exact", "Accepted at 1k", "Error 1k", "Error 100k"], rows: [
      ["Q1", ".468", "91 (9%)", ".035", ".002"], ["Q2", ".718", "72 (7%)", ".041", ".005"], ["Q3", ".917", "28 (3%)", ".030", ".005"],
      ["Q4a", ".418", "249 (25%)", ".025", ".001"], ["Q4b", ".203", "96 (10%)", ".035", ".003"], ["Q5", ".980", "**1.8 (0.2%)**", ".020", ".007"],
    ], note: "20 repeats at N = 1,000 and 5 at N = 100,000 samples generated." } },
    { p: "One hundred times more samples gives about ten times smaller error, the 1/√N rate of Monte Carlo; at " +
      "100,000 samples every answer in every repeat is within 0.014 of exact (Fig. 8). The error is set by the *accepted* samples: " +
      "Q4a keeps 25% and is the most accurate, while Q5’s evidence has probability 0.002, so 1,000 samples keep " +
      "fewer than 2 and even 100,000 keep only 179. Q5’s small error at N = 1,000 is luck, since its true value " +
      "is near 1. Exact inference takes milliseconds on this network; likelihood weighting would suit rare " +
      "evidence better." },
    { fig: { file: F + "T3_sampling_error.png", width: 280, caption: "Rejection-sampling error against the exact answers for " +
      "1,000 and 100,000 samples." } },
    { table: { caption: "Risk multiplier of the cell cost per zone", cols: [1.9, 0.75, 0.75, 0.75, 0.85], align: ["l", "c", "c", "c", "c"], head: ["Scenario", "centre", "north", "south", "east-west"], rows: [
      ["no evidence", "1.46", "1.19", "1.25", "1.22"], ["rain + rush hour", "1.82", "1.38", "1.50", "1.47"],
      ["rush hour + event in centre", "**2.13**", "1.32", "1.42", "1.38"], ["storm + worn van", "2.18", "2.18", "2.18", "2.18"],
    ] } },
    { p: "Routes change only when risk differs between zones; under a storm with a worn van every cell scales by the " +
      "same factor and no route moves. With rush hour and an event in the centre, a trip from (0, 7) to (20, 8) " +
      "changes (Table XIV, Fig. 9): the plain route cuts through 15 centre cells, the risk-aware route goes round " +
      "the west side. It is 4 cost units (3.7%) longer but expects half as many delayed cells. In this scenario 192 " +
      "of 520 cross-town legs change. Our own 3-stop tour does not: the depot lies inside the centre and all stops " +
      "outside it, so every route must leave the centre and the plain tour already takes the cheapest exit." },
    { table: { caption: "A route that changes because of risk", cols: [1.1, 0.8, 0.8, 1.0, 1.2], head: ["Route", "Centre cells", "Plain cost", "Risk cost", "Exp. delayed cells"], align: ["l", "c", "c", "c", "c"], rows: [
      ["plain", "15", "**107**", "194.8", "17.6"], ["risk-aware", "**0**", "111", "**152.1**", "**9.1**"],
    ] } },
    { fig: { file: F + "T3_route_change.png", width: 250, caption: "Plain route (through the centre) and " +
      "risk-aware route (around it) during rush hour with a public event in the centre." } },

    { h2: "Task 4: Configurations and the Dispatcher" },
    { table: { caption: "Configurations over 40 days (mean ± 95% t-interval)", cols: [0.4, 1.15, 1.05, 1.0, 1.0], head: ["", "On-time rate", "Route cost", "Interceptions", "Undelivered"], rows: [
      ["C0", "0.589 ± 0.041", "6,450 ± 186", "25.9 ± 2.2", "7.2 ± 1.3"],
      ["C1", "**0.672 ± 0.037**", "**4,310 ± 159**", "**19.1 ± 1.7**", "**3.7 ± 1.1**"],
      ["C2", "0.659 ± 0.039", "4,351 ± 180", "21.0 ± 2.4", "3.7 ± 1.2"],
    ] } },
    { table: { caption: "Paired differences over the same 40 days", cols: [0.75, 1.3, 0.9, 1.45, 0.6], align: ["l", "l", "c", "c", "c"], head: ["", "Metric", "Mean", "95% CI", "p"], rows: [
      ["C1−C0", "on-time rate", "**+0.083**", "[+0.047, +0.119]", "<0.001"],
      ["C1−C0", "route cost", "**−2,140**", "[−2,375, −1,906]", "<0.001"],
      ["C1−C0", "interceptions", "**−6.8**", "[−9.1, −4.5]", "<0.001"],
      ["C1−C0", "undelivered", "**−3.6**", "[−5.3, −1.8]", "<0.001"],
      ["C1−C0", "late parcels", "−1.3", "[−3.2, +0.6]", "0.17"],
      ["C2−C1", "on-time rate", "−0.013", "[−0.037, +0.011]", "0.29"],
      ["C2−C1", "route cost", "+41", "[−81, +163]", "0.50"],
      ["C2−C1", "slow-cell time", "−5", "[−78, +67]", "0.89"],
      ["C2−C1", "interceptions", "+2.0", "[−0.3, +4.2]", "0.08"],
    ] } },
    { table: { caption: "On-time rate by delivery zone (40 days)", cols: [0.9, 0.75, 0.6, 0.6, 0.6, 1.75], align: ["l", "c", "c", "c", "c", "c"], head: ["Zone", "Parcels", "C0", "C1", "C2", "C2−C1 [95% CI]"], rows: [
      ["centre", "16.7", "0.58", "0.69", "0.66", "−0.026 [−0.077, +0.025]"],
      ["north", "13.2", "0.57", "0.67", "0.67", "−0.002 [−0.045, +0.041]"],
      ["south", "13.9", "0.60", "0.66", "0.67", "+0.011 [−0.040, +0.062]"],
      ["east-west", "15.2", "0.58", "0.66", "0.63", "−0.032 [−0.065, +0.001]"],
    ], note: "Parcels: mean per day. C0 to C2: mean on-time rate." } },
    { fig: { file: "report/figures/configs.png", width: 300, caption: "C0, C1 and C2 over 40 simulated days: means " +
      "with 95% confidence intervals." } },
    { p: "**Scheduling with the CSP is the large gain** (Tables XV–XVI, Fig. 10). C0 packs vans without checking " +
      "trip length or battery: its trips have to wait for a charge 14.9 times a day against 3.5 for C1, it drives 50% " +
      "more, slips 146 more times, meets rivals more often and leaves twice as many parcels undelivered. Only the " +
      "number of late parcels does not change significantly. **Risk-aware costs (C2) change no outcome " +
      "significantly**, on any metric or in any zone (Table XVII); every interval for C2 − C1 includes zero. This " +
      "fits the Task 3 finding: the depot sits in the riskiest zone, so every trip starts and ends there whatever " +
      "the costs say; risk changes only cross-town legs, and trips around the depot have few. Interceptions do not " +
      "fall either, because rivals chase vans, not zones; a rival-aware route would be a natural C3. **More days " +
      "mattered:** over the first 10 days alone the C1 gain is 0.108, above its 40-day value of 0.083." },
    { table: { caption: "Dispatcher on the 10 test requests", cols: [1.45, 0.75, 0.7, 0.75, 0.75, 0.7], head: ["Dispatcher", "Correct", "Wrong tool", "Invented", "Assumed", "Blocked"], align: ["l", "c", "c", "c", "c", "c"], rows: [
      ["rules (no LLM)", "10/10", "0", "0", "0", "2"],
      ["LLM, prompt v1", "10/10", "0", "0", "**1**", "0"],
      ["LLM, prompt v2", "10/10", "0", "0", "0", "0"],
    ], note: "Tests: plain route; stop 3 first; “east corridor” with rain and rush hour; concert in the centre; van 1 breakdown at slot 4; “six” rush parcels; day 3 with the full system; day 3 planner-only; van 7 (must refuse); stop 5 (must refuse)." } },
    { p: "**Dispatcher failures** (Table XVIII). The LLM chose the right tool in every test, mapped “east corridor” " +
      "to the east-west zone, “concert” to a public event and “six” to 6, and refused van 7 and stop " +
      "5 in plain words. The important failure is subtler. With prompt v1, in test 3 it filled in `public_event: " +
      "false` and `vehicle_worn: false`, which the user never said. The answer fell from P(delay) = 0.391 to 0.225, " +
      "**understating the risk by 42%**, and it happened in all three runs that left this rule to the prompt. (In a fourth run our tool descriptions also said to leave such values out, and v1 then assumed nothing, so the wording of either one matters.) The argument check cannot catch it because " +
      "the values are legal, only unasked for, so our test judge reports *assumed* values separately from invented " +
      "ones. Prompt v2 adds one rule, leave out every optional parameter the user did not mention because an " +
      "omitted condition is averaged over, and removed the assumption. Two more failures appeared outside the final run. The model sometimes sent `null` for optional fields, which Groq’s schema check rejected; `null` now means *not given*. Once it used up its rounds and gave no answer, so the last round now asks for one in words, and the judge fails any request without an answer. The rule dispatcher also scored 10/10, but its keywords were written against these requests, so it is a fallback, not a benchmark." },

    // ------------------------------------------------------------------ V
    { h1: "Ethics" },
    { p: "**Who is affected if the risk model delays some neighbourhoods.** Risk-aware costs make vans avoid zones " +
      "the network calls risky. In our city that is the centre, where events concentrate; with an event at rush " +
      "hour, 192 of 520 cross-town legs changed route. A real deployment would learn risk from history, and " +
      "zones with heavy traffic or past delays are often dense or poorer areas. Routing around them can make their " +
      "deliveries later and costlier, which produces more delay data and higher risk estimates: a feedback loop " +
      "that a single λ hides. The people affected are residents and shops of those zones, who did nothing to " +
      "earn the label, and drivers sent on longer detours. **Our safeguards:** risk only multiplies travel cost, it " +
      "never removes a zone or refuses a parcel; every parcel is judged on time against the window first promised " +
      "to the customer, so rescheduling cannot hide lateness; results are reported per zone and per configuration (Table XVII), and the dashboard shows the multiplier of every zone; λ is a visible instance parameter. We found no on-time benefit from C2 in any zone, and the clearest shift, 3 points fewer on-time parcels in the east-west zone, is a loss (not significant). That argues for not deploying risk routing that shifts burden without a measured gain." },
    { p: "**Who is affected if the dispatcher gives a confident but wrong answer.** The dispatcher user acts on its " +
      "numbers, and customers bear the result. Our prompt-v1 model answered a risk question fluently and " +
      "correctly in form, yet assumed two conditions and reported a 42% lower risk; nothing in the reply signalled " +
      "it. **Our safeguards:** a schema and meaning check runs before any tool, and blocked calls go back to the " +
      "model and into the log; the dashboard shows, with every answer, the exact tool, the checked arguments, any " +
      "block and the raw result, so a person can see what was assumed; the prompt forbids filling unmentioned " +
      "conditions, and the test judge flags assumed values; the model refuses impossible requests (van 7, stop 5) " +
      "instead of guessing; the tools only compute and report, so a person still decides what to do; and without " +
      "a key the rule dispatcher takes over rather than failing silently. Remaining risks: ten tests are a small " +
      "sample; requests go to a third-party API, which is acceptable for our synthetic city but would need care with " +
      "real customer addresses." },

    // ------------------------------------------------------------------ VI
    { h1: "Limitations" },
    { bullets: [
      "Slips enter the evaluation (slip_risk), not the tree; expectiminimax would model them exactly at about 4× the branching.",
      "Thirty tuning games could not separate close weight vectors; the tuned weights did not hold up on test games.",
      "One round trip per slot, lockstep movement and the battery-swap rule simplify how real vans move.",
      "Min-conflicts does not optimise cost; a second phase (e.g. annealing that keeps feasibility) could close its 45% cost gap.",
      "Four zones make risk coarse, and the network’s arrows are our assumption; we did not compare structures with a score such as BIC.",
      "Vans do not evade rivals inside the daily simulation; the Task 1 search is used only in the game.",
      "All results come from one generated city and 40 simulated days; they speak for this instance, not for cities in general.",
    ] },

    // ------------------------------------------------------------------ VII
    { h1: "Conclusion" },
    { p: "One reused planner carried four very different techniques. Lookahead with a slip-aware evaluation cut the van’s losses to an interceptor from 60% to 20%, mostly by turning them into draws; backtracking with MRV and forward checking solved all ten daily instances without backing up, while min-conflicts was the only practical choice on the stress day; a learned " +
      "network reproduced its simulator and showed explaining away; and CSP scheduling was the single largest " +
      "improvement to the integrated system. Risk-aware costs changed individual routes but not the daily outcome, most likely because of where our depot lies. The LLM dispatcher was accurate in choosing tools, and its one real failure " +
      "— confidently assuming what the user did not say — was caught only because we tested for it." },

  ],

  appendix: [
    { h1: "Appendix: Learned Congestion Table", num: " " },
    { p: "P(congestion = low / medium / high | zone, rush hour, weather, public event), learned by counting 10,000 " +
      "simulator runs with add-one smoothing. Five of the 48 parent combinations were seen fewer than 10 times (the " +
      "rarest 3 times) and lean on the smoothing; the counts are in `T3_cpt_congestion.md`.", noIndent: true, keepNext: true },
    { full: true, table: { caption: "P(congestion | zone, rush hour, weather, event): low / medium / high", size: 15,
      cols: [1.5, 1.6, 1.6, 1.6, 1.6], align: ["l", "c", "c", "c", "c"],
      head: ["Rush, weather, event", "centre", "north", "south", "east-west"], rows: [
        ["no, clear, no", ".81 / .19 / .00", ".99 / .01 / .00", ".96 / .04 / .00", ".98 / .02 / .00"],
        ["no, clear, yes", ".02 / .66 / .33", ".29 / .67 / .05", ".19 / .73 / .08", ".15 / .76 / .09"],
        ["no, rain, no", ".44 / .54 / .02", ".94 / .06 / .00", ".83 / .17 / .00", ".87 / .13 / .00"],
        ["no, rain, yes", ".01 / .30 / .70", ".05 / .82 / .14", ".02 / .68 / .30", ".06 / .51 / .43"],
        ["no, storm, no", ".13 / .80 / .08", ".62 / .37 / .01", ".42 / .57 / .02", ".48 / .50 / .01"],
        ["no, storm, yes", ".02 / .04 / .94", ".08 / .39 / .54", ".07 / .36 / .57", ".10 / .60 / .30"],
        ["yes, clear, no", ".12 / .75 / .13", ".67 / .33 / .00", ".42 / .58 / .01", ".48 / .50 / .01"],
        ["yes, clear, yes", ".01 / .07 / .92", ".04 / .46 / .50", ".04 / .33 / .63", ".03 / .40 / .57"],
        ["yes, rain, no", ".03 / .55 / .42", ".24 / .70 / .06", ".11 / .78 / .11", ".12 / .77 / .11"],
        ["yes, rain, yes", ".02 / .03 / .95", ".09 / .27 / .64", ".04 / .12 / .84", ".07 / .07 / .86"],
        ["yes, storm, no", ".02 / .22 / .77", ".10 / .66 / .25", ".02 / .65 / .34", ".03 / .66 / .31"],
        ["yes, storm, yes", ".04 / .04 / .92", ".14 / .14 / .71", ".09 / .09 / .82", ".17 / .17 / .67"],
      ] } },
  ],
  references: [
    { h1: "References", num: " " },
    { refs: [
      "S. Russell and P. Norvig, *Artificial Intelligence: A Modern Approach*, 4th ed. Hoboken, NJ, USA: Pearson, 2020.",
      "P. E. Hart, N. J. Nilsson, and B. Raphael, “A formal basis for the heuristic determination of minimum cost paths,” *IEEE Trans. Syst. Sci. Cybern.*, vol. 4, no. 2, pp. 100–107, 1968.",
      "D. E. Knuth and R. W. Moore, “An analysis of alpha-beta pruning,” *Artif. Intell.*, vol. 6, no. 4, pp. 293–326, 1975.",
      "R. M. Haralick and G. L. Elliott, “Increasing tree search efficiency for constraint satisfaction problems,” *Artif. Intell.*, vol. 14, no. 3, pp. 263–313, 1980.",
      "S. Minton, M. D. Johnston, A. B. Philips, and P. Laird, “Minimizing conflicts: A heuristic repair method for constraint satisfaction and scheduling problems,” *Artif. Intell.*, vol. 58, pp. 161–205, 1992.",
      "M. Held and R. M. Karp, “A dynamic programming approach to sequencing problems,” *J. SIAM*, vol. 10, no. 1, pp. 196–210, 1962.",
      "J. Pearl, *Probabilistic Reasoning in Intelligent Systems*. San Mateo, CA, USA: Morgan Kaufmann, 1988.",
      "D. Koller and N. Friedman, *Probabilistic Graphical Models: Principles and Techniques*. Cambridge, MA, USA: MIT Press, 2009.",
      "A. Ankan and A. Panda, “pgmpy: Probabilistic graphical models using Python,” in *Proc. 14th Python in Science Conf.*, 2015, pp. 6–11.",
      "E. B. Wilson, “Probable inference, the law of succession, and statistical inference,” *J. Amer. Statist. Assoc.*, vol. 22, no. 158, pp. 209–212, 1927.",
      "OpenAI, “gpt-oss-120b & gpt-oss-20b model card,” 2025.",
    ] },
  ],
};
