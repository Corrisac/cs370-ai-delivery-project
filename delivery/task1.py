"""Task 1 experiments: node counts, weight tuning, 60 games per van policy, replanning.

Tuning and testing use different seeds (TUNE_SEEDS vs EVAL_SEEDS), so the
reported win rates are not measured on the games the weights were tuned on.
"""
import math
import time

import numpy as np
import pandas as pd
from scipy import stats as st

from delivery.partc import mean_ci
from delivery.rival import (DEFAULT_WEIGHTS, Stats, alphabeta, minimax, play_game)

TUNE_SEEDS = range(1000, 1030)          # 30 games per candidate weight vector
EVAL_SEEDS = range(60)                  # 60 games per policy (brief: at least 30)
TUNE_FACTORS = (0.0, 0.5, 2.0, 4.0)     # multiply one weight at a time by these
NODE_DEPTHS = range(1, 9)


def wilson(k, n, confidence=0.95):
    """Proportion k/n with its Wilson score interval (better than p +- z*se for small n)."""
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    z = st.norm.ppf((1 + confidence) / 2)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, centre - half, centre + half


# ------------------------------------------------------------ nodes per depth

def sample_positions(game, n=20, seed=7):
    """Mid-game positions taken from real games, so the tree sizes are typical."""
    rng = np.random.default_rng(seed)
    out, g = [], 0
    while len(out) < n:
        log = play_game(game, 5000 + g, record=True)
        g += 1
        if len(log.states) > 2:
            out.append(log.states[rng.integers(1, len(log.states))])
    return out


def node_counts(game, w, depths=NODE_DEPTHS, positions=None):
    positions = positions or sample_positions(game)
    rows = []
    for depth in depths:
        for i, pos in enumerate(positions):
            row = dict(depth=depth, position=i)
            values = []
            for name, fn in (("minimax", lambda s: minimax(game, pos, depth, w, s)),
                             ("alphabeta", lambda s: alphabeta(game, pos, depth, w, s, order=False)),
                             ("alphabeta_ordered", lambda s: alphabeta(game, pos, depth, w, s, order=True))):
                stats = Stats()
                t0 = time.perf_counter()
                value, pv = fn(stats)
                row[f"{name}_nodes"] = stats.nodes
                row[f"{name}_ms"] = (time.perf_counter() - t0) * 1000
                values.append(value)
                if name == "minimax":
                    mm_move = pv[:1]
                if name == "alphabeta":
                    ab_move = pv[:1]
            row["same_value"] = abs(values[0] - values[1]) < 1e-6 and abs(values[0] - values[2]) < 1e-6
            row["same_move"] = mm_move == ab_move
            rows.append(row)
    per = pd.DataFrame(rows)
    summary = []
    for depth, grp in per.groupby("depth"):
        r = dict(depth=depth)
        for name in ("minimax", "alphabeta", "alphabeta_ordered"):
            m, h, _ = mean_ci(grp[f"{name}_nodes"])
            r[f"{name}_nodes"], r[f"{name}_ci"] = m, h
            r[f"{name}_ms"] = grp[f"{name}_ms"].mean()
        r["pruned_%"] = 100 * (1 - grp.alphabeta_nodes.sum() / grp.minimax_nodes.sum())
        r["pruned_ordered_%"] = 100 * (1 - grp.alphabeta_ordered_nodes.sum() / grp.minimax_nodes.sum())
        r["same_value"] = f"{int(grp.same_value.sum())}/{len(grp)}"
        r["same_move"] = f"{int(grp.same_move.sum())}/{len(grp)}"
        summary.append(r)
    return per, pd.DataFrame(summary)


# ------------------------------------------------------------ weight tuning

def score_weights(game, w, seeds=TUNE_SEEDS):
    res = [play_game(game, s, w=w).result for s in seeds]
    wins, draws, losses = res.count("win"), res.count("draw"), res.count("loss")
    return wins, draws, losses, wins - losses


def tune_weights(game, base=DEFAULT_WEIGHTS, factors=TUNE_FACTORS, passes=2):
    """Coordinate search: change one weight at a time, keep a change only if it
    raises wins - losses on the 30 tuning games."""
    best = dict(base)
    wins, draws, losses, best_score = score_weights(game, best)
    rows = [dict(step="start", feature="-", factor=1.0, weight="-", wins=wins, draws=draws,
                 losses=losses, score=best_score, kept=True)]
    for p in range(passes):
        for feat in list(best):
            cur = best[feat]
            for f in factors:
                cand = dict(best, **{feat: cur * f})
                wins, draws, losses, score = score_weights(game, cand)
                kept = score > best_score
                rows.append(dict(step=f"pass {p + 1}", feature=feat, factor=f, weight=cur * f,
                                 wins=wins, draws=draws, losses=losses, score=score, kept=kept))
                if kept:
                    best, best_score = cand, score
            # if a factor was kept, `best` moved; the next feature starts from it
    return best, pd.DataFrame(rows)


# ------------------------------------------------------------ evaluation games

def policies(tuned, d):
    """d: the search depth of our instance."""
    return [
        ("OEL route, ignores rival", dict(policy="oel")),
        *[(f"Alpha-Beta d={k}, tuned", dict(depth=k, w=tuned)) for k in (1, 3) if k < d],
        (f"Alpha-Beta d={d}, first weights", dict(w=DEFAULT_WEIGHTS)),
        (f"Alpha-Beta d={d}, tuned", dict(w=tuned)),
        (f"Minimax d={d}, tuned", dict(policy="minimax", w=tuned, order=False)),
        (f"Alpha-Beta d={d} (no ordering), tuned", dict(w=tuned, order=False)),
        (f"Alpha-Beta d={d}, tuned, vs searching rival", dict(w=tuned, rival="alphabeta")),
    ]


def run_games(game, tuned, seeds=EVAL_SEEDS):
    rows = []
    for name, kw in policies(tuned, game.city.adversary_search_depth):
        for s in seeds:
            t0 = time.perf_counter()
            log = play_game(game, s, **kw)
            moves = max(log.turns, 1)
            rows.append(dict(policy=name, seed=s, result=log.result, turns=log.turns,
                             delivered=log.delivered, fuel_left=log.fuel_left,
                             searches=log.searches, nodes=log.nodes,
                             nodes_per_search=log.nodes / max(log.searches, 1),
                             slips=log.slips, replans_slip=log.replans_slip,
                             replans_rival=log.replans_rival, replans_horizon=log.replans_horizon,
                             replans_forced=log.replans_slip + log.replans_rival,
                             forced_per_100_moves=100 * (log.replans_slip + log.replans_rival) / moves,
                             seconds=time.perf_counter() - t0))
    return pd.DataFrame(rows)


def summarise_games(df):
    out = []
    for name in dict.fromkeys(df.policy):
        g = df[df.policy == name]
        n = len(g)
        r = dict(policy=name, games=n)
        for res in ("win", "draw", "loss"):
            p, lo, hi = wilson(int((g.result == res).sum()), n)
            r[f"{res}_%"] = 100 * p
            r[f"{res}_ci"] = f"[{100 * lo:.0f}, {100 * hi:.0f}]"
        for col in ("delivered", "nodes_per_search", "replans_slip", "replans_rival", "forced_per_100_moves"):
            m, h, _ = mean_ci(g[col])
            r[col], r[f"{col}_ci"] = m, h
        r["s_per_game"] = g.seconds.mean()
        out.append(r)
    return pd.DataFrame(out)


# ------------------------------------------------------------ why the rival rests

def rival_speed_study(city, rests=(0, 3, 2), seeds=range(30)):
    """Same 30 games at three rival speeds, for the OEL route and our Alpha-Beta van.
    rest=0: rival moves every round; 3: two rounds in three; 2: every other round."""
    from delivery.rival import RivalGame
    rows = []
    speed = {0: "1 (same as van)", 3: "2/3", 2: "1/2"}
    for rest in rests:
        game = RivalGame(city, rival_rest=rest)
        for name, kw in (("OEL route, ignores rival", dict(policy="oel")),
                         (f"Alpha-Beta d={city.adversary_search_depth}", dict())):
            res = [play_game(game, s, **kw).result for s in seeds]
            n = len(res)
            rows.append(dict(rival_speed=speed.get(rest, f"rest {rest}"), van=name, games=n,
                             win_pct=100 * res.count("win") / n, draw_pct=100 * res.count("draw") / n,
                             loss_pct=100 * res.count("loss") / n))
    return pd.DataFrame(rows)
