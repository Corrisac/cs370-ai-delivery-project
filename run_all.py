"""Reproduce every table and figure.

    python run_all.py            # everything (OEL + project)
    python run_all.py oel        # OEL only (about 3-4 minutes)
    python run_all.py viva       # OEL Parts A and B on our city only (under a minute),
                                 # for rerunning after a live parameter change

Viva parameter changes go in OVERRIDES, for example
    OVERRIDES = {"terrain_cost": {"mud": 9}, "delivery_stops": [[15, 1], [21, 17], [0, 1]]}
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from members import STAMP
from delivery.instance import load_city
from delivery.costmap import cost_map_vectorised, benchmark
from delivery.reflex import run_reflex, all_tie_break_orders
from delivery.viz import plot_city, stamp_figure
from delivery import partb as B
from delivery import partc as C

OVERRIDES = {}

OEL_OUT = Path("results/oel")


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
    ax[0].axhline(100, color="grey", ls="--", label="memory cap (100 nodes)")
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
    df, trails = B.fog_study()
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


def main(parts):
    OEL_OUT.mkdir(parents=True, exist_ok=True)
    city = load_city(OVERRIDES)
    if "oel" in parts or "viva" in parts:
        oel_part_a(city)
        oel_part_b(city)
    if "oel" in parts:
        oel_part_c(city)
    say(f"done; outputs in {OEL_OUT}/")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")       # Windows consoles default to cp1252
    main(sys.argv[1:] or ["oel", "project"])
