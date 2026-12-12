"""Plotting helpers. Every figure carries the group stamp (required)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch

from members import STAMP
from oel_instance import TERRAINS

# blocked, road, grass, mud, ford
TERRAIN_COLOURS = ["#2b2b2b", "#d9d9d9", "#9ccc65", "#a1887f", "#64b5f6"]


def stamp_figure(fig):
    fig.text(0.5, 0.005, STAMP, ha="center", va="bottom", fontsize=7, color="#444")


def plot_city(city, paths=None, title="", out=None, highlight=None):
    """Draw the grid, start, stops, tunnels and any number of named paths."""
    paths = paths or {}
    fig, ax = plt.subplots(figsize=(7.5, 7.8))
    ax.imshow(city.grid + 1, cmap=ListedColormap(TERRAIN_COLOURS), vmin=0, vmax=4)

    for (name, path), colour in zip(paths.items(), ["#d32f2f", "#7b1fa2", "#ef6c00", "#00838f"]):
        ys, xs = zip(*path)
        ax.plot(xs, ys, "-", color=colour, lw=2.2, label=name, alpha=0.9)

    for i, (a, b) in enumerate(city.tunnels):
        ax.plot([a[1], b[1]], [a[0], b[0]], ":", color="#6a1b9a", lw=1)
        for cell in (a, b):
            ax.text(cell[1], cell[0], f"T{i + 1}", ha="center", va="center",
                    fontsize=7, color="white", fontweight="bold",
                    bbox=dict(boxstyle="circle,pad=0.15", fc="#6a1b9a", ec="none"))
    ax.text(city.start[1], city.start[0], "S", ha="center", va="center", fontweight="bold",
            color="white", bbox=dict(boxstyle="square,pad=0.2", fc="#1565c0", ec="none"))
    for i, s in enumerate(city.stops):
        ice = s == city.ice_cream_stop          # third twist: pink = ice cream parcel
        ax.text(s[1], s[0], str(i + 1), ha="center", va="center", fontweight="bold",
                color="black", bbox=dict(boxstyle="circle,pad=0.2",
                                         fc="#f48fb1" if ice else "#ffd600", ec="black"))
    for cell in highlight or []:
        ax.add_patch(plt.Rectangle((cell[1] - 0.5, cell[0] - 0.5), 1, 1,
                                   fill=False, ec="#d32f2f", lw=2.5))

    legend = [Patch(fc="#f48fb1", ec="black", label="ice-cream stop")] + [
        Patch(fc=TERRAIN_COLOURS[0], label="blocked")] + [
        Patch(fc=TERRAIN_COLOURS[i + 1], label=f"{t} ({city.terrain_cost[t]})")
        for i, t in enumerate(TERRAINS)]
    handles, _ = ax.get_legend_handles_labels()
    ax.legend(handles=legend + handles, loc="upper center", bbox_to_anchor=(0.5, -0.03),
              ncol=4, fontsize=8, frameon=False)
    ax.set_xticks(range(city.n))
    ax.set_yticks(range(city.n))
    ax.tick_params(labelsize=6)
    ax.set_title(title or f"City {city.instance_id} ({city.n}x{city.n})")
    stamp_figure(fig)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    if out:
        fig.savefig(out, dpi=150)
        plt.close(fig)
    return fig
