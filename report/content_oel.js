// Text of the OEL report. Every number comes from results/oel/* (python run_all.py oel)
// or from docs/partA_modelling.md, partB_search.md and partC_experiments.md, which quote the same files.
// Build: node report/build_report.js report/content_oel.js report/CS370_OEL_Report.docx
const F = "results/oel/";

module.exports = {
  stamp: "Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)",
  title: "Autonomous Delivery Agent in a Foggy City with Teleport Tunnels and Melting Ice Cream: Modelling and Informed Search",
  authors: [["Syed Muhammad Ali Jawwad", "510557"], ["Muhammad Aashir Aslam", "506616"], ["Ameer Usman", "509042"]],
  affiliation: "CS-370 Artificial Intelligence — Open Ended Lab — instance 6a5c84de",
  abstract:
    "We model a delivery van that must serve three stops in a generated 22×22 grid city with four terrain costs, " +
    "two assigned twists (teleport tunnels and fog) and a third twist of our own, a melting ice-cream parcel that " +
    "adds a cost to every move until it is delivered. We describe the agent with PEAS, classify the environment, " +
    "show that a simple reflex agent loops forever under all 24 tie-break orders, and formulate delivery as one " +
    "search problem over position and delivered stops. We implement BFS, UCS, DLS, IDS, greedy best-first search " +
    "and A* from scratch, and design a heuristic, portal-tour-and-melt (PTM), that solves a relaxed city exactly. " +
    "We prove PTM admissible and consistent and check both on all 3,056 states. The textbook baselines turn out " +
    "not to be admissible here, because a tunnel can beat any walk; in 5 of 21 cities they return a non-optimal " +
    "route. A* with PTM is optimal in all 21 cities and expands 61% fewer nodes than UCS and 41% fewer than the best " +
    "admissible baseline. An ablation shows the tunnel term keeps PTM admissible and the stop-order term keeps it consistent.",
  keywords: "informed search, A*, admissible heuristic, consistency, iterative deepening, partial observability, PEAS",

  body: [
    // ------------------------------------------------------------------ I
    { h1: "Introduction" },
    { p: "An autonomous delivery van starts at a depot and must deliver parcels to several stops in a grid city where " +
      "cells cost different amounts to enter and some are blocked [1]. Our city comes from `oel_instance.py` with " +
      "the three CMS IDs (instance `6a5c84de`): a 22×22 grid with 96 blocked cells, road 2, grass 5, mud 6, ford 7, " +
      "the depot at (10, 11) and stops at (15, 1), (21, 17) and (0, 1). The brief asks for 4–6 stops, but the " +
      "generator draws 3–6 and gave us 3; we kept the generated city, and all code works for any number of stops." },
    { p: "Section II models the agent and its environment, Section III formulates the search problem and our " +
      "heuristic with its proofs, Section IV gives the results on our city and on 20 seeded scenarios, and " +
      "Section V the limitations. `python run_all.py oel` reproduces every table and figure in about four minutes; " +
      "each one carries the group stamp." },

    // ------------------------------------------------------------------ II
    { h1: "Problem Modelling" },
    { h2: "Twists" },
    { p: "The generator assigned teleport tunnels and fog; the instructor approved our third twist, melting ice " +
      "cream. Each changes the state, the transitions or the cost function (Table I). All settings are parameters, " +
      "so a change at the viva is one line in `OVERRIDES` of `run_all.py`." },
    { table: { caption: "The three twists", cols: [0.95, 2.3, 2.05], align: ["l", "l", "l"], head: ["Twist", "Rule", "What it changes"], rows: [
      ["Teleport tunnels", "T1 (18, 2) ↔ (12, 18) and T2 (15, 6) ↔ (20, 13); standing on an end, jump to the other for cost 3", "transitions: non-local edges, so grid distance is no longer a lower bound"],
      ["Fog", "the agent sees only cells within Chebyshev distance 2 (a 5×5 window)", "observability: the agent must remember the cells it has seen"],
      ["Melting ice cream (ours)", "the parcel for (0, 1), the stop farthest from the depot, melts: +1 on every move or jump until it is delivered", "cost: a move’s cost depends on what is delivered; the best stop order can change"],
    ] } },
    { h2: "Cost Map" },
    { p: "The grid is a NumPy array of terrain codes; the cost map is one lookup, `lut[grid]`, masked to infinity on " +
      "blocked cells [8]. A plain Python loop gives an identical map (asserted). Best of five runs, the vectorised " +
      "version is 5× faster on our 484 cells, 42× on a random 100×100 grid and 23× on 1000×1000 (200 ms against " +
      "8.5 ms). On our city both take well under a millisecond; the gap matters when maps are rebuilt many times, " +
      "as in the 21 cities of Section IV." },
    { h2: "PEAS and Environment" },
    { table: { caption: "PEAS of the delivery agent", cols: [1.05, 4.25], align: ["l", "l"], head: ["", "Description"], rows: [
      ["Performance", "all 3 parcels delivered; total cost (terrain + 3 per jump + 1 per move while the ice cream is on board) as low as possible; no illegal move; few fog replans; time and memory within limits"],
      ["Environment", "22×22 city, four terrains, blocked cells, depot, 3 stops (one ice cream), 2 tunnels, fog beyond 2 cells"],
      ["Actuators", "move N, S, E or W; jump through a tunnel; drop a parcel at a stop"],
      ["Sensors", "own position; a scanner for terrain, obstacles and tunnel ends within radius 2; the delivered-parcel list"],
    ] } },
    { table: { caption: "Environment classification", cols: [1.0, 1.15, 3.15], align: ["l", "l", "l"], head: ["Property", "Our city", "Why"], rows: [
      ["Observable", "**partially**", "fog hides everything beyond a 5×5 window"],
      ["Deterministic", "deterministic", "a move or jump always ends in the intended cell"],
      ["Episodic", "sequential", "every move changes what is reachable and which parcels remain"],
      ["Static", "static", "nothing changes while the agent decides"],
      ["Discrete", "discrete", "finite cells, five actions, finite delivered sets"],
      ["Agents", "single", "only our van acts"],
    ] } },
    { h2: "Agent Type" },
    { p: "We use a **model-based, utility-based** agent. It must be model-based because the percept, a 5×5 window, " +
      "does not show where the walls are: the agent keeps the map revealed so far, the delivered parcels and the " +
      "tunnel network. It must be utility-based because many routes reach every stop but their costs differ " +
      "widely (road 2 against ford 7, tunnels for 3), so it minimises total cost rather than merely reaching the goal." },
    { p: "**A simple reflex agent fails.** We tested the rule “step to the free neighbour closest (Manhattan) to the " +
      "nearest undelivered stop, preferring cheaper terrain” with no memory. From the depot it heads for (15, 1). " +
      "At (15, 3) the cell to the west is blocked and three neighbours tie at distance 3; it steps to (14, 3), from " +
      "where (15, 3) ties best again. It bounces between the two cells forever: cost 61 after 15 steps, no parcel " +
      "delivered (Fig. 1). Because it is deterministic and memoryless, a repeated (position, parcels left) pair " +
      "proves it never escapes. A better tie-break does not help: under all 24 orders of the four directions it " +
      "gets stuck, at (15, 3) or as early as (9, 8) ↔ (9, 7) after 6 steps. The percept cannot say which of several " +
      "equal-looking moves leads anywhere, and without memory the agent cannot notice that it repeats itself." },
    { fig: { file: F + "A_reflex_failure.png", width: 250, caption: "The simple reflex agent trapped between (15, 3) " +
      "and (14, 3) on its way from the depot S to stop 1." } },

    // ------------------------------------------------------------------ III
    { h1: "Search" },
    { h2: "Formulation" },
    { table: { caption: "Search problem", cols: [0.95, 4.35], align: ["l", "l"], head: ["Element", "Definition"], rows: [
      ["State", "(row, col, mask); mask is the 3-bit set of delivered stops, which also says whether the ice cream is still on board"],
      ["Initial", "(10, 11, 000): the depot, nothing delivered"],
      ["Actions", "N, S, E, W into a free cell; JUMP on a tunnel end; entering a stop delivers its parcel"],
      ["Step cost", "terrain of the cell entered, or 3 for a jump, **+1 while (0, 1) is undelivered**"],
      ["Goal", "mask = 111"],
      ["Size", "3,056 reachable states"],
    ] } },
    { p: "Fog does not enter the search state. The agent searches the same problem on its *belief map*: seen cells " +
      "have their true cost and unseen cells are assumed to be road, the cheapest terrain, so the plan stays " +
      "optimistic. It replans whenever it sees that its plan crosses a cell that is not what it assumed." },
    { h2: "Algorithms" },
    { p: "BFS, UCS, depth-limited search (DLS), iterative deepening (IDS) [4], greedy best-first search and A* [2] are " +
      "written from scratch on one problem interface. UCS, greedy search and A* use a binary heap and a closed set; " +
      "A* never re-opens a closed state, so it relies on a consistent heuristic. DLS and IDS are tree searches that " +
      "store only the current path. Every run counts nodes expanded, the most nodes stored, runtime and peak memory " +
      "(`tracemalloc`)." },
    { h2: "Our Heuristic: Portal Tour plus Melt (PTM)" },
    { p: "PTM solves a **relaxed city** exactly: no walls and every cell costs c_min = 2, but the tunnels and the melt " +
      "rule stay. (1) The portal distance L(a, b) is the cheaper of walking, w · Manhattan(a, b), and walking to a " +
      "tunnel end, jumping and continuing, through one or both tunnels. Distances between key points (stops and " +
      "tunnel ends) are precomputed once with Floyd–Warshall [5], so L(pos, b) is a few additions. The per-move " +
      "weight w is c_min + 1 while the ice cream is on board and c_min after; a jump weighs 3, plus 1 while hot. " +
      "(2) The cheapest order of the undelivered stops comes from a Held–Karp dynamic programme over subsets [6], " +
      "cached, with hot weights before the ice-cream stop and cold weights after. With R the undelivered stops:" },
    { eq: "h(n) = min over s ∈ R of [ L(pos, s) + Tour(s, R \\ {s}) ]" },
    { p: "**Admissibility.** Take any real route from state n to the goal. Each real move enters a cell of cost at " +
      "least c_min and changes the Manhattan position by exactly 1; each jump costs exactly 3; the melt penalty is " +
      "paid on exactly the same moves in both cities, because it depends only on what is delivered. So the route " +
      "replayed in the relaxed city costs no more than in the real one. The portal distances are exact shortest " +
      "paths in the wall-free relaxed city and Held–Karp checks every order, so h(n) is the optimal relaxed cost, " +
      "which is at most the cost of the replayed route. Hence h(n) ≤ h*(n) [3]." },
    { p: "**Consistency.** h is the exact optimal cost-to-go of the relaxed problem, so h(n) ≤ c′(n, n′) + h(n′) for every " +
      "relaxed step. Every real step is also a relaxed step with c′ ≤ c, so h(n) ≤ c(n, n′) + h(n′)." },
    { p: "**Checked on our city.** We computed the true cost-to-go h* of all 3,056 states by a backward Dijkstra [7] " +
      "from the goal states and tested h ≤ h* on every state and h(s) ≤ c(s, s′) + h(s′) on every edge (Table V)." },
    { table: { caption: "Heuristics on our city and over 21 cities", cols: [1.75, 0.65, 0.65, 0.5, 0.85, 0.9],
      align: ["l", "c", "c", "c", "r", "r"], head: ["Heuristic", "Admiss.", "Consist.", "h/h*", "Expanded", "Optimal"], rows: [
      ["zero (= UCS)", "yes", "yes", "0.00", "2,248", "21/21"],
      ["B1 textbook, nearest stop", "**no**", "no", "0.34", "1,742", "**16/21**"],
      ["B2 textbook, farthest stop", "**no**", "no", "0.43", "1,595", "**16/21**"],
      ["B1t tunnel-aware, nearest", "yes", "yes", "0.28", "1,872", "21/21"],
      ["B2t tunnel-aware, farthest", "yes", "yes", "0.35", "1,823", "21/21"],
      ["**PTM (ours)**", "**yes**", "**yes**", "**0.50**", "**1,386**", "**21/21**"],
    ], note: "B1, B2: Manhattan distance × c_min. h/h*: mean over all states. Expanded: A* on our city. Optimal: cities of 21 where A* was optimal. B1 and B2 overestimate in 62 states, by up to 19." } },
    { p: "The textbook baselines B1 and B2 are **not admissible in our city**: near a tunnel end a jump is cheaper than " +
      "any walk, so Manhattan distance overestimates by up to 19. They still found the optimum on our city, but " +
      "in 5 of the 21 cities of Section IV they did not (up to 3% worse). Made tunnel-aware (B1t, B2t) they are " +
      "admissible but weak. PTM is the most informed admissible heuristic: 24% fewer expansions than B2t and 38% " +
      "fewer than UCS on our city." },

    // ------------------------------------------------------------------ IV
    { h1: "Results" },
    { h2: "Our City" },
    { table: { caption: "Six algorithms on our city", cols: [1.15, 0.6, 0.6, 1.05, 1.0], align: ["l", "r", "r", "r", "r"],
      head: ["Algorithm", "Cost", "Moves", "Expanded", "Max stored"], rows: [
      ["BFS", "273", "48", "1,852", "1,997"],
      ["UCS", "**242**", "51", "2,248", "2,340"],
      ["DLS (limit 48)", "–", "–", "300,000 (cap)", "240"],
      ["IDS", "–", "–", "300,000 (cap)", "75"],
      ["Greedy (PTM)", "268", "56", "**65**", "159"],
      ["A* (PTM)", "**242**", "51", "1,386", "1,753"],
    ] } },
    { p: "UCS and A* both return the optimum, 242 (Table VI, Fig. 2): deliver (21, 17), take tunnel T2 from (20, 13) " +
      "to (15, 6), deliver (15, 1) and finish with the ice cream at (0, 1). A* expands 38% fewer nodes. BFS finds " +
      "the fewest moves but ignores terrain and costs 13% more; greedy search expands only 65 nodes but costs 11% " +
      "more. DLS and IDS never finish: with about 50 moves and two or three useful moves per step the tree is far " +
      "too large." },
    { fig: { file: F + "B_routes.png", width: 270, caption: "Routes of A* (optimal, 242), BFS (273) and greedy search " +
      "(268). A* uses tunnel T2 to come back west after stop 2." } },
    { p: "**Inadmissible heuristic.** “Sum of Manhattan distances to every undelivered stop × mean terrain cost (5)” " +
      "overestimates in 2,011 of 3,056 states (mean h/h* = 1.37). A* with it expands 566 nodes instead of 1,386, " +
      "2.4× fewer, but returns cost 289: **47 more (+19.4%)**. It serves the nearest stop (15, 1) first, jumps " +
      "through T2 for (21, 17) and must cross the west side again for the ice cream, which melts all the way." },
    { p: "**IDS under a memory limit.** IDS never finishes the full problem, so we used single-delivery sub-problems " +
      "2 to 16 moves deep with a cap of 100 stored nodes (Table VII, Fig. 3). IDS stores only its path, so its " +
      "memory grows linearly and stays under the cap; A* exceeds it from depth 12. But IDS repeats every shallower " +
      "level, and its work grows about 5× every two moves, to 960,463 expansions at depth 16, about 10¹⁷ for " +
      "our 50-move route. It also minimises moves, not cost, so its routes cost up to 5 more. On the full problem " +
      "A* stores up to 1,753 nodes and fails under a cap of 1,500." },
    { table: { caption: "A* and IDS with a cap of 100 stored nodes", cols: [0.55, 0.75, 0.85, 1.05, 0.7, 0.95, 0.6],
      align: ["c", "r", "r", "c", "r", "r", "r"], head: ["Depth", "A* stored", "A* exp.", "A* cap 100", "IDS stored", "IDS exp.", "IDS cost"], rows: [
      ["2", "16", "4", "solved", "10", "4", "+0"],
      ["8", "46", "20", "solved", "40", "1,084", "+1"],
      ["12", "107", "60", "**fails**", "60", "36,234", "+5"],
      ["16", "108", "63", "**fails**", "80", "960,463", "+1"],
    ], note: "IDS cost: extra path cost compared with A*." } },
    { fig: { file: F + "B_ids_memory.png", caption: "Memory (left) and expansions (right, log scale) of A* and IDS " +
      "against solution depth." } },
    { p: "**The twists in action.** With a view radius of 2 the fogged agent replans 25 times and pays 297, 23% more " +
      "than with full knowledge, because it keeps meeting walls and costly terrain where it assumed road; from " +
      "radius 5 it reaches the optimum (Table VIII). The melt penalty of 1 adds 51 to the optimal cost without " +
      "changing the stop order; at penalty 3 the planner accepts 29 more terrain cost to deliver the ice cream " +
      "first, so the twist really changes the plan." },
    { table: { caption: "Fog radius and melt penalty", cols: [1.1, 0.8, 0.8, 2.6], align: ["l", "r", "r", "l"],
      head: ["Setting", "Cost", "Replans", "Notes"], rows: [
      ["fog radius 1", "369", "40", "180 of 484 cells seen"],
      ["**fog radius 2 (ours)**", "**297**", "25", "210 cells seen"],
      ["fog radius 3", "267", "19", "264 cells seen"],
      ["fog radius 5", "242", "14", "optimal; 413 cells seen"],
      ["melt 0", "191", "–", "order (21, 17), (15, 1), (0, 1)"],
      ["**melt 1 (ours)**", "**242**", "–", "same order; terrain cost 191"],
      ["melt 3", "286", "–", "**(0, 1) first**; terrain cost 220"],
    ] } },

    { h2: "Twenty Seeded Scenarios" },
    { p: "Scenario *i* is the city the generator makes for our CMS IDs plus the extra ID `SCENARIO-i`, so anyone can " +
      "regenerate it. The 20 scenarios range from 20×20 to 40×40 with 3 to 6 stops and their own terrain costs, " +
      "and each keeps our twist rules. Table IX gives mean ± 95% confidence interval (t-distribution, n = 21 " +
      "including our city). Raw costs are not comparable between cities, so we also divide each cost by the UCS " +
      "optimum of its city. DLS and IDS had a cap of 30,000 expansions and solved none." },
    { table: { caption: "Algorithms over 21 cities (mean ± 95% CI)", cols: [0.95, 0.9, 1.15, 1.0, 0.75],
      align: ["l", "c", "r", "r", "r"], head: ["Algorithm", "Cost / opt.", "Expanded", "Memory (KiB)", "Time (ms)"], rows: [
      ["BFS", "1.163 ± 0.081", "9,959 ± 4,000", "2,174 ± 1,019", "63 ± 26"],
      ["UCS", "**1.000**", "9,636 ± 3,381", "2,607 ± 1,071", "76 ± 28"],
      ["Greedy (PTM)", "1.225 ± 0.087", "**98 ± 49**", "28 ± 13", "**2.8**"],
      ["A* (PTM)", "**1.000**", "3,763 ± 1,621", "1,024 ± 500", "84 ± 37"],
    ], note: "DLS and IDS: 0/21 solved within 30,000 expansions, using 24 and 6 KiB." } },
    { p: "A* with PTM is optimal in every city and expands **61% fewer nodes** than UCS with about 60% less memory. " +
      "BFS is 16% and greedy search 22% more expensive on average; greedy search is about 30× faster than A*. " +
      "Each PTM call does a few distance lookups, so on these small cities A* takes about as long as UCS despite " +
      "the far smaller search." },
    { h2: "Ablation" },
    { table: { caption: "PTM ablation over 21 cities", cols: [1.65, 0.8, 1.05, 1.15], align: ["l", "c", "c", "r"],
      head: ["Variant", "Optimal", "Cost / opt.", "Expanded"], rows: [
      ["PTM full", "21/21", "1.000", "3,763 ± 1,621"],
      ["without tunnels", "**13/21**", "1.020 ± 0.027", "3,381 ± 1,441"],
      ["without melt term", "21/21", "1.000", "4,474 ± 1,843"],
      ["without stop order", "**20/21**", "1.001 ± 0.001", "5,568 ± 2,194"],
      ["without melt and order", "21/21", "1.000", "6,337 ± 2,409"],
    ] } },
    { p: "Each component has a distinct role (Table X). The **tunnel term** keeps PTM admissible: without it A* " +
      "expands 10% fewer nodes only because h overestimates, and it returns a non-optimal route in 8 of 21 cities, " +
      "up to 27% worse. The **melt term** saves 16% of expansions at no loss. The **stop order** is the largest " +
      "gain, 32%; without it h is still admissible but not consistent, because the farthest stop can switch when " +
      "a stop is delivered, and in one city our A*, which never re-opens closed states, returned a slightly worse " +
      "route. Consistency, not only admissibility, matters for graph search." },

    // ------------------------------------------------------------------ V
    { h1: "Limitations" },
    { bullets: [
      "One generated city with 3 stops; the 20 scenarios share our twist rules, so they test the method, not other twists.",
      "PTM’s gain in time is smaller than its gain in nodes on small cities, because each call costs a few lookups.",
      "The fogged agent assumes unseen cells are road; a learned prior would replan less but might lose optimism.",
      "DLS and IDS were only compared on sub-problems, because the full problem is out of their reach.",
    ] },
    { h1: "Conclusion" },
    { p: "Our twists change the problem in ways that matter for search. Tunnels make the textbook heuristics " +
      "inadmissible, fog makes the agent model-based and the melting ice cream changes the cost function and can " +
      "change the order of stops. Solving a relaxed city exactly gave a heuristic that is admissible, consistent " +
      "and the most informed we tested, optimal in all 21 cities with 61% fewer expansions than UCS. The same " +
      "planner is reused in our semester project." },
  ],

  appendix: [],

  references: [
    { h1: "References", num: " " },
    { refs: [
      "S. Russell and P. Norvig, *Artificial Intelligence: A Modern Approach*, 4th ed. Hoboken, NJ, USA: Pearson, 2020.",
      "P. E. Hart, N. J. Nilsson, and B. Raphael, “A formal basis for the heuristic determination of minimum cost paths,” *IEEE Trans. Syst. Sci. Cybern.*, vol. 4, no. 2, pp. 100–107, 1968.",
      "J. Pearl, *Heuristics: Intelligent Search Strategies for Computer Problem Solving*. Reading, MA, USA: Addison-Wesley, 1984.",
      "R. E. Korf, “Depth-first iterative-deepening: An optimal admissible tree search,” *Artif. Intell.*, vol. 27, no. 1, pp. 97–109, 1985.",
      "R. W. Floyd, “Algorithm 97: Shortest path,” *Commun. ACM*, vol. 5, no. 6, p. 345, 1962.",
      "M. Held and R. M. Karp, “A dynamic programming approach to sequencing problems,” *J. SIAM*, vol. 10, no. 1, pp. 196–210, 1962.",
      "E. W. Dijkstra, “A note on two problems in connexion with graphs,” *Numer. Math.*, vol. 1, pp. 269–271, 1959.",
      "C. R. Harris *et al.*, “Array programming with NumPy,” *Nature*, vol. 585, pp. 357–362, 2020.",
    ] },
  ],
};
