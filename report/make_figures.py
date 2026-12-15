"""Figures made only for the IEEE report (column-width versions). Run from the repository root:
    python report/make_figures.py
Writes report/figures/*.png. Every figure carries the group stamp (brief, section 3.3)."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from members import STAMP  # noqa: E402

OUT = ROOT / "report" / "figures"


def stamp_figure(fig):
    """Group stamp at a size that fits a 3.5-inch IEEE column."""
    fig.text(0.5, 0.0, STAMP, ha="center", va="bottom", fontsize=4.6, color="#444")
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

INK, MUTED, LINE = "#1f2328", "#57606a", "#8c959f"
FILL = {"core": "#dbe9fb", "task": "#eef1f4", "llm": "#fde8d7", "ui": "#e3f4e8"}


def box(ax, x, y, w, h, title, body, kind):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.06",
                                fc=FILL[kind], ec=LINE, lw=0.8))
    ax.text(x + w / 2, y + h - 0.13, title, ha="center", va="top", fontsize=7.0, weight="bold", color=INK)
    ax.text(x + w / 2, y + h - 0.40, body, ha="center", va="top", fontsize=6.0, color=MUTED, linespacing=1.25)


def arrow(ax, a, b, label=None, off=(0, 0)):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=0.9, shrinkA=2, shrinkB=2))
    if label:
        ax.text((a[0] + b[0]) / 2 + off[0], (a[1] + b[1]) / 2 + off[1], label, fontsize=5.8, color=MUTED,
                ha="center", va="center", style="italic")


def system_figure():
    fig, ax = plt.subplots(figsize=(3.5, 3.9), dpi=300)
    ax.set_xlim(0, 7)
    ax.set_ylim(0, 7.8)
    ax.axis("off")
    # top: user, dispatcher, dashboard
    box(ax, 0.1, 6.45, 3.2, 1.25, "LLM dispatcher", "Groq gpt-oss-120b\n4 tools, argument check\nbefore every call", "llm")
    box(ax, 3.7, 6.45, 3.2, 1.25, "Dashboard", "Streamlit: live map,\nschedule, risk, rival,\ndispatcher, evidence", "ui")
    # middle: control tower
    box(ax, 0.9, 4.25, 5.2, 1.55, "Control tower (Task 4)", "daily loop: schedule, route, drive with slips\nand rivals, reschedule on each disruption;\nC0 / C1 / C2 configurations", "core")
    # tasks
    box(ax, 0.1, 1.95, 2.15, 1.75, "Rival (T1)", "game, Minimax,\nAlpha-Beta d=5,\nown evaluation,\nslips 0.27", "task")
    box(ax, 2.425, 1.95, 2.15, 1.75, "CSP (T2)", "BT + MRV + FC,\nmin-conflicts,\nconstraints (a)-(f)", "task")
    box(ax, 4.75, 1.95, 2.15, 1.75, "Risk BN (T3)", "7 nodes, counted\nCPTs, exact and\nrejection sampling", "task")
    # bottom: OEL planner
    box(ax, 0.9, 0.1, 5.2, 1.3, "OEL planner (reused)", "A* + PTM;  plan(start, goals),  cost(a, b)\ntunnels, fog, melting ice cream", "core")
    arrow(ax, (1.7, 6.45), (2.3, 5.8), "tool calls", (-0.55, 0))
    arrow(ax, (5.3, 5.8), (5.3, 6.45), "replay frames", (0.62, 0))
    arrow(ax, (1.6, 4.25), (1.2, 3.7))
    arrow(ax, (3.5, 4.25), (3.5, 3.7))
    arrow(ax, (5.4, 4.25), (5.8, 3.7))
    arrow(ax, (1.2, 1.95), (1.8, 1.4), "cost tables", (-0.62, 0))
    arrow(ax, (3.5, 1.95), (3.5, 1.4), "cost(a, b)", (0.5, 0))
    arrow(ax, (5.8, 1.95), (5.2, 1.4), "risk costs", (0.62, 0))
    stamp_figure(fig)
    fig.savefig(OUT / "system.png", bbox_inches="tight", dpi=300)
    plt.close(fig)


def configs_figure():
    df = pd.read_csv(ROOT / "results" / "project" / "T4_configs.csv").set_index("config")
    panels = [("on_time_rate", "On-time delivery rate", "{:.2f}"), ("route_cost", "Total route cost", "{:,.0f}"),
              ("interceptions", "Rival interceptions", "{:.1f}"), ("delay_time", "Time lost to slow cells", "{:,.0f}")]
    fig, axes = plt.subplots(2, 2, figsize=(3.5, 3.2), dpi=300)
    for ax, (col, title, fmt) in zip(axes.flat, panels):
        x = range(len(df))
        ax.bar(x, df[col], width=0.55, color="#338ced", edgecolor="none", zorder=2)
        ax.errorbar(x, df[col], yerr=df[f"{col} ±95%"], fmt="none", ecolor=INK, elinewidth=0.9, capsize=2.5, zorder=3)
        ax.set_xticks(list(x), df.index, fontsize=7)
        ax.set_title(title, fontsize=7.6, color=INK, pad=4)
        ax.tick_params(axis="y", labelsize=6.5, colors=MUTED, length=2)
        ax.tick_params(axis="x", length=0)
        ax.grid(axis="y", color="#e6e8eb", lw=0.6, zorder=0)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(LINE)
        for i, v in enumerate(df[col]):
            ax.text(i, v / 2, fmt.format(v), ha="center", va="center", fontsize=5.5, color="white", weight="bold", zorder=4)
    fig.tight_layout(h_pad=1.0, w_pad=1.0, rect=(0, 0.04, 1, 1))
    stamp_figure(fig)
    fig.savefig(OUT / "configs.png", bbox_inches="tight", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    system_figure()
    configs_figure()
    print("figures written to", OUT)
