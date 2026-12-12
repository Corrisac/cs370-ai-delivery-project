"""Reproduce every table and figure.

    python run_all.py            # everything (OEL + project)
    python run_all.py oel        # OEL only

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

OVERRIDES = {}

OEL_OUT = Path("results/oel")


def say(*msg):
    print(f"[{STAMP}]", *msg)


def save_table(df, name, out_dir):
    df.to_csv(out_dir / f"{name}.csv", index=False)
    (out_dir / f"{name}.md").write_text(f"{STAMP}\n\n{df.to_markdown(index=False, floatfmt='.3f')}\n")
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


def main(parts):
    OEL_OUT.mkdir(parents=True, exist_ok=True)
    city = load_city(OVERRIDES)
    if "oel" in parts:
        oel_part_a(city)
        # Part B and C are added here as they are built.
    say(f"done; outputs in {OEL_OUT}/")


if __name__ == "__main__":
    main(sys.argv[1:] or ["oel", "project"])
