"""Cost map: the cost of stepping INTO each cell (np.inf for blocked cells).

Part A.1 asks for a vectorised build and a speed comparison with a plain loop.
"""
import time
import numpy as np

from oel_instance import TERRAINS


def cost_lookup(terrain_cost):
    """Terrain index -> cost, in the grid's encoding order (road, grass, mud, ford)."""
    return np.array([terrain_cost[t] for t in TERRAINS], dtype=float)


def cost_map_vectorised(grid, terrain_cost):
    lut = cost_lookup(terrain_cost)
    # Fancy indexing maps every cell in one step; blocked cells (-1) get inf.
    return np.where(grid >= 0, lut[np.clip(grid, 0, None)], np.inf)


def cost_map_loop(grid, terrain_cost):
    n_rows, n_cols = len(grid), len(grid[0])
    out = [[0.0] * n_cols for _ in range(n_rows)]
    for r in range(n_rows):
        for c in range(n_cols):
            v = grid[r][c]
            out[r][c] = float("inf") if v < 0 else float(terrain_cost[TERRAINS[v]])
    return out


def random_grid(n, rng, density=0.2):
    """Grid with the same terrain mix as oel_instance.py, for scaling tests."""
    grid = rng.choice(4, size=(n, n), p=[0.4, 0.3, 0.2, 0.1])
    grid[rng.random((n, n)) < density] = -1
    return grid


def _best_time(fn, repeats):
    best = float("inf")
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - t0)
    return best


def benchmark(city_grid, terrain_cost, sizes=(100, 250, 500, 1000), seed=0, repeats=5):
    """Return rows: grid size, loop seconds, vectorised seconds, speed-up.

    The loop version gets a plain Python list (its natural input); converting
    the array is not counted against either side. Both outputs are checked equal.
    """
    rng = np.random.default_rng(seed)
    grids = [("our city", city_grid)] + [(f"random {n}x{n}", random_grid(n, rng)) for n in sizes]
    rows = []
    for label, grid in grids:
        as_list = grid.tolist()
        vec = cost_map_vectorised(grid, terrain_cost)
        assert np.array_equal(vec, np.array(cost_map_loop(as_list, terrain_cost)))
        t_loop = _best_time(lambda: cost_map_loop(as_list, terrain_cost), repeats)
        t_vec = _best_time(lambda: cost_map_vectorised(grid, terrain_cost), repeats)
        rows.append({"grid": label, "cells": grid.size, "loop_ms": t_loop * 1e3,
                     "vectorised_ms": t_vec * 1e3, "speedup": t_loop / t_vec})
    return rows
