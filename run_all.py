"""Reproduce every table and figure.

    python run_all.py            # everything (OEL + project)
    python run_all.py oel        # OEL only (about 3-4 minutes)
    python run_all.py viva       # OEL Parts A and B on our city only (under a minute),
                                 # for rerunning after a live parameter change
    python run_all.py project    # semester project tasks
    python run_all.py task1      # project Task 1 only (rival game, about 2 minutes)
    python run_all.py task2      # project Task 2 only (fleet scheduling CSP, about 5 minutes)
    python run_all.py task3      # project Task 3 only (Bayesian risk network, under a minute)
    python run_all.py task4      # project Task 4 only (C0/C1/C2 over 40 days + dispatcher tests, about 2 minutes)
    python run_all.py dispatcher # only the 10 dispatcher requests (under a minute)

Viva parameter changes go in settings.py. Runs with a change are written to
results_viva/, so the results behind the reports stay as they are.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from members import STAMP
from settings import OVERRIDES
from delivery.instance import our_city
from delivery.costmap import cost_map_vectorised, benchmark
from delivery.reflex import run_reflex, all_tie_break_orders
from delivery.viz import plot_city, stamp_figure, schedule_chart
from delivery import partb as B
from delivery import partc as C
from delivery import task1 as T1
from delivery.rival import RivalGame, play_game
from delivery import task2 as T2
from delivery import task3 as T3
from delivery.risk import RiskModel, STATES as BN_STATES, PARENTS as BN_PARENTS, zone_of
from delivery import task4 as T4
from delivery.control import ControlTower

RESULTS = Path("results_viva" if OVERRIDES else "results")
OEL_OUT = RESULTS / "oel"
PROJECT_OUT = RESULTS / "project"


def say(*msg):
    print(f"[{STAMP}]", *msg)


def save_table(df, name, out_dir):
    df.to_csv(out_dir / f"{name}.csv", index=False)
    (out_dir / f"{name}.md").write_text(f"{STAMP}\n\n{df.to_markdown(index=False, floatfmt='.3f')}\n",
                                        encoding="utf-8")
    say(f"{name}:\n{df.to_string(index=False, float_format=lambda v: f'{v:.3f}')}")


def oel_part_a(city):
    say("=== OEL Part A: problem modelling ===")
    say(f"instance {city.instance_id}: {city.n}x{city.n}, start {city.start}, stops {city.stops}")
    say(f"twists: {city.twists}; tunnels {city.tunnels}; fog radius {city.fog_radius}")
    say(f"third twist (melting ice cream): parcel for {city.ice_cream_stop}, "
        f"+{city.melt_penalty} per move until delivered")
    plot_city(city, title=f"City {city.instance_id}: start, stops and tunnels",
              out=OEL_OUT / "A_city_map.png")

    # A.1 cost map: vectorised vs loop
    df = pd.DataFrame(benchmark(city.grid, city.terrain_cost))
    save_table(df, "A_costmap_benchmark", OEL_OUT)
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.loglog(df.cells, df.loop_ms, "o-", label="plain Python loop")
    ax.loglog(df.cells, df.vectorised_ms, "s-", label="NumPy vectorised")
    ax.set_xlabel("cells in grid")
    ax.set_ylabel("best of 5 runs (ms)")
    ax.set_title("Cost-map construction time")
    ax.legend()
    ax.grid(True, which="both", alpha=0.3)
    stamp_figure(fig)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OEL_OUT / "A_costmap_benchmark.png", dpi=150)
    plt.close(fig)

    # A.4 simple reflex agent failure
    cost_map = cost_map_vectorised(city.grid, city.terrain_cost)
    run = run_reflex(city, cost_map)
    say(f"simple reflex agent: {run['outcome']} after {run['steps']} steps, cost {run['cost']:.0f}")
    if "loop" in run:
        say(f"  repeats {run['loop']} forever while trying to reach stop {run['target']}")
    plot_city(city, paths={"simple reflex agent": run["path"]}, highlight=run.get("loop"),
              title="Simple reflex agent gets trapped (loop highlighted)",
              out=OEL_OUT / "A_reflex_failure.png")
    orders = pd.DataFrame(all_tie_break_orders(city, cost_map))
    save_table(orders, "A_reflex_tie_breaks", OEL_OUT)
    say(f"reflex agent fails under {(orders.outcome != 'delivered all').sum()} of "
        f"{len(orders)} tie-break orders")


def oel_part_b(city):
    say("=== OEL Part B: search ===")
    say(f"third twist: ice cream for {city.ice_cream_stop}, +{city.melt_penalty}/move until delivered")

    # B.1 + B.2: all six algorithms on the one search problem
    df, results = B.compare_algorithms(city)
    save_table(df, "B_algorithms", OEL_OUT)
    paths = {name: results[name].states for name in ("A* (PTM)", "BFS", "Greedy (PTM)")}
    plot_city(city, paths={f"{n} (cost {results[n].cost:.0f})": p for n, p in paths.items()},
              title="Routes found by A*, BFS and Greedy", out=OEL_OUT / "B_routes.png")

    # B.3: our heuristic vs baselines, admissibility and consistency on every state/edge
    df, h_star = B.compare_heuristics(city)
    save_table(df, "B_heuristics", OEL_OUT)
    save_table(B.ablation(city, h_star), "B_ablation", OEL_OUT)

    # B.4: inadmissible heuristic -> worse plan
    df, gap = B.inadmissible_gap(city)
    save_table(df, "B_inadmissible_gap", OEL_OUT)
    say(f"inadmissible heuristic: cost {gap['bad'].cost:.0f} vs optimal {gap['good'].cost:.0f} "
        f"(gap {gap['gap']:.0f} = {gap['gap_pct']:.1f}%), "
        f"{gap['bad'].expanded} vs {gap['good'].expanded} nodes expanded")
    plot_city(city, paths={f"A* + PTM (cost {gap['good'].cost:.0f})": gap["good"].states,
                           f"A* + inadmissible (cost {gap['bad'].cost:.0f})": gap["bad"].states},
              title="Admissible vs inadmissible heuristic", out=OEL_OUT / "B_inadmissible_routes.png")

    # B.5: IDS vs A* under a memory limit
    df = B.ids_memory_study(city)
    save_table(df, "B_ids_memory", OEL_OUT)
    save_table(B.memory_cap_full_problem(city), "B_astar_memory_cap_full", OEL_OUT)
    fig, ax = plt.subplots(1, 2, figsize=(10, 4))
    ax[0].plot(df.depth_moves, df["A*_nodes_stored"], "o-", label="A* (PTM)")
    ax[0].plot(df.depth_moves, df.IDS_nodes_stored, "s-", label="IDS")
    ax[0].axhline(B.MEMORY_CAP, color="grey", ls="--", label=f"memory cap ({B.MEMORY_CAP} nodes)")
    ax[0].set(xlabel="solution depth (moves)", ylabel="max nodes stored", title="Memory")
    ax[1].semilogy(df.depth_moves, df["A*_expanded"], "o-", label="A* (PTM)")
    ax[1].semilogy(df.depth_moves, df.IDS_expanded, "s-", label="IDS")
    ax[1].set(xlabel="solution depth (moves)", ylabel="nodes expanded (log)", title="Time")
    for a in ax:
        a.legend()
        a.grid(alpha=0.3)
    stamp_figure(fig)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OEL_OUT / "B_ids_memory.png", dpi=150)
    plt.close(fig)

    # Twists in action: fog radius and melting ice cream
    df, trails = B.fog_study(city)
    save_table(df, "B_fog", OEL_OUT)
    plot_city(city, paths={f"fog radius {city.fog_radius} (cost "
                           f"{df.set_index('fog_radius').path_cost[city.fog_radius]:.0f})":
                           trails[city.fog_radius],
                           f"no fog / A* (cost {results['A* (PTM)'].cost:.0f})": results["A* (PTM)"].states},
              title="Fog: route walked while exploring vs full-knowledge route",
              out=OEL_OUT / "B_fog_route.png")
    save_table(B.melt_effect(city), "B_melt_effect", OEL_OUT)


def ci_bar_chart(summary, label_col, metrics, titles, out, log=()):
    """One panel per metric: mean with 95% CI error bars."""
    fig, axes = plt.subplots(1, len(metrics), figsize=(4.2 * len(metrics), 4.6))
    for ax, m, title in zip(axes, metrics, titles):
        s = summary.dropna(subset=[m])
        ax.bar(range(len(s)), s[m], yerr=s[f"{m} ±95%"].fillna(0), capsize=4,
               color="#5c8dd6", edgecolor="black", lw=0.5)
        ax.set_xticks(range(len(s)))
        ax.set_xticklabels(s[label_col], rotation=40, ha="right", fontsize=8)
        ax.set_title(title, fontsize=10)
        if m in log:
            ax.set_yscale("log")
        ax.grid(axis="y", alpha=0.3)
    stamp_figure(fig)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out, dpi=150)
    plt.close(fig)


def oel_part_c(city):
    say(f"=== OEL Part C: our city + {C.N_SCENARIOS} seeded scenarios, mean ± 95% CI ===")
    cities = C.scenario_cities(city)
    scen = pd.DataFrame([{"scenario": lbl, "instance_id": c.instance_id, "grid": f"{c.n}x{c.n}",
                          "stops": len(c.stops), "terrain_cost": str(c.terrain_cost),
                          "start": str(c.start), "tunnels": str(c.tunnels)} for lbl, c in cities])
    save_table(scen, "C_scenarios", OEL_OUT)

    metrics = ["path_cost", "cost_vs_optimal", "nodes_expanded", "runtime_ms", "peak_memory_kib"]
    runs = C.run_algorithms(cities)
    runs.to_csv(OEL_OUT / "C_algorithms_per_scenario.csv", index=False)
    summary = C.summarise(runs, "algorithm", metrics)
    save_table(summary, "C_algorithms_summary", OEL_OUT)
    ci_bar_chart(summary, "algorithm", ["cost_vs_optimal", "nodes_expanded", "runtime_ms", "peak_memory_kib"],
                 ["Path cost / optimal", "Nodes expanded (log)", "Runtime ms (log)", "Peak memory KiB (log)"],
                 OEL_OUT / "C_algorithms_ci.png", log=("nodes_expanded", "runtime_ms", "peak_memory_kib"))

    h_runs = C.run_heuristics(cities)
    h_runs.to_csv(OEL_OUT / "C_heuristics_per_scenario.csv", index=False)
    h_summary = C.summarise(h_runs, "heuristic", metrics[1:])
    save_table(h_summary, "C_heuristics_summary", OEL_OUT)
    ci_bar_chart(h_summary, "heuristic", ["nodes_expanded", "runtime_ms", "cost_vs_optimal"],
                 ["A* nodes expanded", "A* runtime ms", "Path cost / optimal"],
                 OEL_OUT / "C_heuristics_ci.png")

    a_runs = C.run_heuristics(cities, variants="ablation")
    a_runs.to_csv(OEL_OUT / "C_ablation_per_scenario.csv", index=False)
    a_summary = C.summarise(a_runs, "heuristic", metrics[1:])
    save_table(a_summary, "C_ablation_summary", OEL_OUT)
    ci_bar_chart(a_summary, "heuristic", ["nodes_expanded", "cost_vs_optimal"],
                 ["A* nodes expanded", "Path cost / optimal"], OEL_OUT / "C_ablation_ci.png")


def project_task1(city):
    say("=== Project Task 1: rival agent (Minimax / Alpha-Beta) ===")
    game = RivalGame(city)
    say(f"rival: {city.adversary}, search depth {city.adversary_search_depth}, slip {city.slip_probability}; "
        f"fuel {game.fuel0:.0f} (2 x optimal {game.optimal_cost:.0f}), turn limit {game.max_turns}, "
        f"rival rests every {game.rival_rest} rounds")
    out = PROJECT_OUT

    # 1. nodes searched per depth
    per, nodes = T1.node_counts(game, T1.DEFAULT_WEIGHTS)
    per.to_csv(out / "T1_nodes_per_position.csv", index=False)
    save_table(nodes, "T1_nodes_per_depth", out)
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    for col, label, mk in (("minimax", "Minimax", "o-"), ("alphabeta", "Alpha-Beta", "s-"),
                           ("alphabeta_ordered", "Alpha-Beta + move ordering", "^-")):
        ax.errorbar(nodes.depth, nodes[f"{col}_nodes"], yerr=nodes[f"{col}_ci"], fmt=mk, capsize=3, label=label)
    ax.set_yscale("log")
    ax.set_xlabel("search depth (plies)")
    ax.set_ylabel("nodes searched per move (mean, 95% CI)")
    ax.set_title(f"Task 1: nodes searched, {per.position.nunique()} mid-game positions")
    ax.grid(alpha=0.3)
    ax.legend()
    stamp_figure(fig)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out / "T1_nodes_per_depth.png", dpi=150)
    plt.close(fig)

    # 1b. why the rival rests every other round
    save_table(T1.rival_speed_study(city), "T1_rival_speed", out)

    # 2. weight tuning on separate seeds
    tuned, tuning = T1.tune_weights(game)
    save_table(tuning, "T1_weight_tuning", out)
    say(f"tuned weights: {tuned}")
    pd.DataFrame([dict(feature=k, first=T1.DEFAULT_WEIGHTS[k], tuned=v) for k, v in tuned.items()]).pipe(
        save_table, "T1_weights", out)

    # 3. 60 test games per policy
    games = T1.run_games(game, tuned)
    games.to_csv(out / "T1_games.csv", index=False)
    summary = T1.summarise_games(games)
    save_table(summary, "T1_results", out)
    d = city.adversary_search_depth
    mm = games[games.policy == f"Minimax d={d}, tuned"].result.tolist()
    ab = games[games.policy == f"Alpha-Beta d={d} (no ordering), tuned"].result.tolist()
    say(f"Minimax and Alpha-Beta (same move order) gave identical games: {mm == ab}")

    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    x = range(len(summary))
    for k, (res, colour) in enumerate((("win", "#2e7d32"), ("draw", "#9e9e9e"), ("loss", "#c62828"))):
        lo_hi = summary[f"{res}_ci"].str.strip("[]").str.split(", ", expand=True).astype(float)
        err = [summary[f"{res}_%"] - lo_hi[0], lo_hi[1] - summary[f"{res}_%"]]
        ax.bar([i + (k - 1) * 0.27 for i in x], summary[f"{res}_%"], 0.27, yerr=err, capsize=3,
               color=colour, edgecolor="black", lw=0.4, label=res)
    ax.set_xticks(list(x))
    ax.set_xticklabels(summary.policy, rotation=30, ha="right", fontsize=8)
    ax.set_ylabel(f"% of {len(T1.EVAL_SEEDS)} games (95% Wilson CI)")
    ax.set_title("Task 1: game results per van policy")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    stamp_figure(fig)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out / "T1_results.png", dpi=150)
    plt.close(fig)

    # 4. one recorded game: a win for the tuned van
    tuned_games = games[(games.policy == f"Alpha-Beta d={d}, tuned") & (games.result == "win")]
    seed = int(tuned_games.seed.iloc[0]) if len(tuned_games) else 0
    log = play_game(game, seed, w=tuned, record=True)
    plot_city(city, {"our van": log.van_path, "rival": log.rival_path},
              title=f"Task 1: game seed {seed} ({log.result}, {log.slips} slips boxed)",
              out=out / "T1_example_game.png", highlight=log.slip_cells)


def project_task2(city):
    say("=== Project Task 2: fleet scheduling CSP ===")
    from delivery.fleet import make_planners, trip_limits
    planners = make_planners(city)
    budget, battery = trip_limits(city, planners)
    ext = city.project
    say(f"fleet {ext['fleet_size']}, capacity {ext['vehicle_capacity']}, capabilities {ext['vehicle_capabilities']}, "
        f"{ext['parcels_per_day']} parcels/day, stress {ext['stress_test_parcels']}, {ext['horizon_slots']} slots, "
        f"window {ext['time_window_width_slots']}, {ext['charging_bays']} charging bay(s); "
        f"trip budget {budget}, battery {battery:.0f}")
    out = PROJECT_OUT
    runs, keep = T2.run(city, planners)
    runs.to_csv(out / "T2_runs.csv", index=False)
    save_table(T2.summarise(runs), "T2_results", out)

    for size, name in (("daily", "BT + MRV + FC"), ("stress", "Min-conflicts")):
        day, csp, res = keep[(size, name)]
        if not res.solved:
            continue
        table = T2.schedule_table(day, csp, res)
        save_table(table, f"T2_schedule_{size}", out)
        schedule_chart(day, table, f"Task 2: {size} instance ({len(day.parcels)} parcels), solved by {name}",
                       out / f"T2_schedule_{size}.png")

    fig, ax = plt.subplots(figsize=(6.4, 4))
    for size in ("daily", "stress"):
        res = keep[(size, "Min-conflicts")][2]
        ax.plot(res.history, label=f"{size} ({len(keep[(size, 'Min-conflicts')][0].parcels)} parcels)")
    ax.set_xlabel("min-conflicts step")
    ax.set_ylabel("conflicted variables")
    ax.set_title("Task 2: min-conflicts convergence (day 0)")
    ax.grid(alpha=0.3)
    ax.legend()
    stamp_figure(fig)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out / "T2_min_conflicts.png", dpi=150)
    plt.close(fig)


def draw_network(risk, out):
    """The Bayesian network graph, drawn by hand (no graph library)."""
    pos = {"zone": (0.12, 0.86), "weather": (0.62, 0.9), "rush_hour": (0.9, 0.78),
           "public_event": (0.1, 0.5), "vehicle_condition": (0.88, 0.42),
           "congestion": (0.36, 0.5), "delay": (0.6, 0.12)}
    extra = set(risk.city.project["bn_extra_causes"])
    fig, ax = plt.subplots(figsize=(7.5, 5.2))
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(0, 1.02)
    boxes = {}
    for node, (x, y) in pos.items():
        colour = "#ffe0b2" if node in extra else "#ffcdd2" if node == "delay" else "#bbdefb"
        boxes[node] = ax.text(x, y, f"{node}\n({'/'.join(BN_STATES[node])})", ha="center", va="center",
                              fontsize=8.5, bbox=dict(boxstyle="round,pad=0.5", fc=colour, ec="#37474f"))
    fig.canvas.draw()                                   # so the boxes have sizes for clipping the arrows
    for node, parents in BN_PARENTS.items():
        for p in parents:
            ax.annotate("", xy=pos[node], xytext=pos[p],
                        arrowprops=dict(arrowstyle="-|>", lw=1.4, color="#455a64", mutation_scale=14,
                                        patchA=boxes[p].get_bbox_patch(), patchB=boxes[node].get_bbox_patch(),
                                        shrinkA=3, shrinkB=3))
    ax.text(0.02, 0.02, "orange = extra causes from our instance", fontsize=8, color="#e65100",
            transform=ax.transAxes)
    ax.axis("off")
    ax.set_title(f"Task 3: delivery-risk Bayesian network ({len(BN_PARENTS)} nodes, "
                 f"{sum(len(v) for v in BN_PARENTS.values())} edges)")
    stamp_figure(fig)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out, dpi=150)
    plt.close(fig)


def project_task3(city):
    say("=== Project Task 3: delivery risk (Bayesian network) ===")
    out = PROJECT_OUT
    risk = RiskModel(city)
    say(f"simulator runs: {len(risk.data)}; lambda = {risk.lam}; delay rate in the runs "
        f"{(risk.data.delay == 'yes').mean():.3f}; extra causes {city.project['bn_extra_causes']}")
    risk.data.to_csv(out / "T3_simulator_runs.csv", index=False)
    draw_network(risk, out / "T3_network.png")
    cpts = T3.cpt_tables(risk)
    cpts.to_csv(out / "T3_cpts.csv", index=False)
    for node in ("weather", "rush_hour", "vehicle_condition", "public_event"):
        save_table(cpts[cpts.node == node].drop(columns="node"), f"T3_cpt_{node}", out)
    save_table(cpts[cpts.node == "delay"].drop(columns=["node", "true_p"]), "T3_cpt_delay", out)
    cong = cpts[cpts.node == "congestion"].pivot_table(index="parents", columns="state", values="p")
    save_table(cong.reset_index()[["parents", "low", "medium", "high"]], "T3_cpt_congestion", out)

    save_table(T3.exact_queries(risk), "T3_exact_queries", out)
    per, comp = T3.sampling_vs_exact(risk)
    per.to_csv(out / "T3_sampling_runs.csv", index=False)
    save_table(comp, "T3_sampling_vs_exact", out)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    qs = list(dict.fromkeys(comp["query"]))
    for k, (n, _) in enumerate(T3.SAMPLE_SIZES):
        c = comp[comp.samples == n]
        ax.bar([i + (k - 0.5) * 0.38 for i in range(len(qs))], c.mean_abs_error, 0.38,
               label=f"{n:,} samples", edgecolor="black", lw=0.4)
    ax.set_xticks(range(len(qs)))
    ax.set_xticklabels(qs)
    ax.set_yscale("log")
    ax.set_ylabel("mean |estimate - exact|")
    ax.set_title("Task 3: our rejection sampling vs exact inference")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    stamp_figure(fig)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out / "T3_sampling_error.png", dpi=150)
    plt.close(fig)

    save_table(T3.scenario_risks(risk), "T3_zone_risk", out)
    legs, tours, info = T3.route_change(risk)
    save_table(legs, "T3_route_change", out)
    save_table(tours, "T3_tour_under_risk", out)
    say(f"scenario '{info['scenario']}': {info['changed']} of {info['pairs']} cross-town legs change route")
    lo, hi = city.n // 4, city.n - 1 - city.n // 4
    zr = info["zone_risk"]
    plot_city(city, {"plain route (OEL costs)": info["p0"], "risk-aware route": info["p1"]},
              title=f"Task 3: {info['a']} -> {info['b']} under '{info['scenario']}'",
              out=out / "T3_route_change.png",
              boxes=[(lo, lo, hi, hi, f"centre zone, P(delay)={zr['centre']:.2f}")])


def project_task4(city):
    say("=== Project Task 4: integrated control tower, C0 / C1 / C2 ===")
    out = PROJECT_OUT
    tower = ControlTower(city)
    say(f"disruptions: {city.project['disruptions']}")
    runs, zones = T4.run_days(tower)
    runs.to_csv(out / "T4_days.csv", index=False)
    summary = T4.summarise(runs)
    save_table(summary, "T4_configs", out)
    zones.to_csv(out / "T4_zones_per_day.csv", index=False)
    save_table(T4.zone_table(zones), "T4_zones", out)
    diffs = pd.concat([T4.paired(runs, "C0", "C1"), T4.paired(runs, "C1", "C2"), T4.paired(runs, "C0", "C2")])
    save_table(diffs, "T4_paired_differences", out)
    ci_bar_chart(summary, "config", ["on_time_rate", "route_cost", "interceptions", "delay_time"],
                 ["On-time delivery rate", "Total route cost", "Rival interceptions", "Time lost to slow cells"],
                 out / "T4_configs.png")

    # one recorded day for the report: every van's trips in one slot
    log = tower.run_day("C2", 0, record=True)
    for line in log.events:
        say(line)
    # the slot of the breakdown if there is one, otherwise the busiest slot
    broke = [e for e in city.project["disruptions"] if e["type"] == "vehicle_breakdown"]
    trips_in = [t["slot"] for t in log.trips]
    slot = broke[0]["slot"] if broke and broke[0]["slot"] in trips_in else max(set(trips_in), key=trips_in.count)
    note = f" (after van {broke[0]['target']} broke down)" if broke and slot == broke[0]["slot"] else ""
    paths = {f"van {t['van']} ({t['parcels']}p)": t["path"] for t in log.trips if t["slot"] == slot}
    rivals = log.rival_tracks[slot]
    paths.update({f"rival {k + 1}": tr for k, tr in enumerate(rivals[:1])})
    plot_city(city, dict(list(paths.items())[:4]), title=f"Task 4: day 0, C2, slot {slot}{note}",
              out=out / "T4_day0_trips.png")

    project_dispatcher(city, tower)


def project_dispatcher(city, tower=None):
    say("=== Project Task 4: dispatcher, 10 test requests ===")
    out = PROJECT_OUT
    tower = tower or ControlTower(city)
    from delivery.dispatcher import evaluate_dispatchers, summarise_dispatchers
    table, summary_d = evaluate_dispatchers(city, tower)
    old = out / "T4_dispatcher_tests.csv"
    if not table.dispatcher.str.startswith("LLM").any() and old.exists():
        # LLM unavailable today (no key or daily limit): keep the last complete LLM rows instead of losing them
        prev = pd.read_csv(old)
        llm = prev[prev.dispatcher.str.startswith("LLM")]
        if len(llm) and not llm.verdict.str.startswith("ERROR").any():
            say("keeping the previous LLM test rows")
            table = pd.concat([table, llm], ignore_index=True)
            summary_d = summarise_dispatchers(table)
    save_table(table, "T4_dispatcher_tests", out)
    save_table(summary_d, "T4_dispatcher_summary", out)


def main(parts):
    OEL_OUT.mkdir(parents=True, exist_ok=True)
    PROJECT_OUT.mkdir(parents=True, exist_ok=True)
    city = our_city()
    if OVERRIDES:
        say(f"CHANGED PARAMETERS: {OVERRIDES}; outputs go to {RESULTS}/")
    if "oel" in parts or "viva" in parts:
        oel_part_a(city)
        oel_part_b(city)
    if "oel" in parts:
        oel_part_c(city)
    if "project" in parts or "task1" in parts:
        project_task1(city)
    if "project" in parts or "task2" in parts:
        project_task2(city)
    if "project" in parts or "task3" in parts:
        project_task3(city)
    if "project" in parts or "task4" in parts:
        project_task4(city)
    if "dispatcher" in parts:
        project_dispatcher(city)
    say(f"done; outputs in {RESULTS}/")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")       # Windows consoles default to cp1252
    main(sys.argv[1:] or ["oel", "project"])
