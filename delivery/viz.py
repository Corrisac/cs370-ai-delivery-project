"""Plotting helpers. Every figure carries the group stamp (required)."""
import numpy as np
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


def plot_city(city, paths=None, title="", out=None, highlight=None, boxes=None):
    """Draw the grid, start, stops, tunnels and any number of named paths.
    boxes: [(r0, c0, r1, c1, label)] outlines, e.g. a risk zone."""
    paths = paths or {}
    fig, ax = plt.subplots(figsize=(7.5, 7.8))
    ax.imshow(city.grid + 1, cmap=ListedColormap(TERRAIN_COLOURS), vmin=0, vmax=4)

    for k, ((name, path), colour) in enumerate(zip(paths.items(),
                                                    ["#d32f2f", "#1565c0", "#ef6c00", "#00838f"])):
        off = (k - (len(paths) - 1) / 2) * 0.12          # small offset so routes don't hide each other
        xs, ys = [], []
        for i, cell in enumerate(path):
            r, c = cell[0], cell[1]
            if i and abs(r - path[i - 1][0]) + abs(c - path[i - 1][1]) > 1:
                xs.append(float("nan"))                  # tunnel jump: break the line
                ys.append(float("nan"))
            xs.append(c + off)
            ys.append(r + off)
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

    for r0, c0, r1, c1, label in boxes or []:
        ax.add_patch(plt.Rectangle((c0 - 0.5, r0 - 0.5), c1 - c0 + 1, r1 - r0 + 1, fill=False,
                                   ec="#6a1b9a", lw=2.2, ls="--"))
        ax.text(c0 - 0.3, r0 - 0.15, label, color="#6a1b9a", fontsize=8, fontweight="bold", va="top",
                bbox=dict(fc="white", ec="none", alpha=0.8, pad=1))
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


def schedule_chart(day, table, title, out=None):
    """Vehicles x slots: parcels per trip, charging slot, tunnel-closed slots shaded."""
    grid = np.zeros((day.fleet, day.horizon))
    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    for t in day.tunnel_closed:
        ax.axvspan(t - 0.5, t + 0.5, color="#ede7f6", zorder=0)
    for _, r in table.iterrows():
        if r.classes == "CHARGING":
            ax.text(r.slot, r.vehicle, "charge", ha="center", va="center", fontsize=8, color="#1b5e20",
                    fontweight="bold", bbox=dict(boxstyle="round,pad=0.25", fc="#c8e6c9", ec="#1b5e20"))
        else:
            grid[r.vehicle, r.slot] = r.parcels
            ax.text(r.slot, r.vehicle, f"{r.parcels}p\n{r.tour_cost:.0f}", ha="center", va="center", fontsize=7)
    masked = np.ma.masked_where(grid == 0, grid)
    im = ax.imshow(masked, cmap="Blues", vmin=0, vmax=day.capacity, aspect="auto", alpha=0.85)
    ax.set_xticks(range(day.horizon))
    ax.set_xticklabels([f"{t}{'*' if t in day.tunnel_closed else ''}" for t in range(day.horizon)])
    ax.set_yticks(range(day.fleet))
    ax.set_yticklabels([f"V{v} ({'/'.join(sorted(day.capabilities[v] - {'standard'})) or 'std'})"
                        for v in range(day.fleet)], fontsize=8)
    ax.set_xlabel("time slot (* = tunnels closed for maintenance)")
    ax.set_title(title, fontsize=10)
    fig.colorbar(im, ax=ax, label="parcels in trip", fraction=0.03)
    stamp_figure(fig)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    if out:
        fig.savefig(out, dpi=150)
        plt.close(fig)
    return fig
