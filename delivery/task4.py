"""Task 4 experiments: C0 / C1 / C2 over N_DAYS simulated days.

Days are paired: on day d every configuration faces the same world (weather,
events, cell delays, slip draws, rival dens), so the differences C1 - C0 and C2 - C1
are measured on matched days. Paired t-intervals on those differences are
tighter than comparing the three means separately.
"""
import numpy as np
import pandas as pd
from scipy import stats as st

from delivery.control import CONFIGS, zone_on_time
from delivery.partc import mean_ci

N_DAYS = 40                 # the brief asks for at least 10; one day varies a lot, so we run 40
METRICS = ("on_time_rate", "route_cost", "interceptions", "delay_time", "late", "undelivered",
           "battery_waits", "battery_swaps", "slips")


def run_days(tower, days=range(N_DAYS)):
    """One row per day and configuration, and one row per day, configuration and zone."""
    rows, zones = [], []
    for d in days:
        for cfg in CONFIGS:
            log = tower.run_day(cfg, d)
            rows.append(dict(day=d, config=cfg, parcels=log.parcels, on_time=log.on_time,
                             on_time_rate=log.on_time_rate, late=log.late, undelivered=log.undelivered,
                             route_cost=log.route_cost, interceptions=log.interceptions,
                             delay_time=log.delay_time, battery_waits=log.battery_waits,
                             battery_swaps=log.battery_swaps, slips=log.slips,
                             max_parcels_per_trip=max((t["parcels"] for t in log.trips), default=0),
                             reschedules=log.reschedules, trips=len(log.trips),
                             schedulers="; ".join(log.schedule_methods)))
            zones += [dict(day=d, config=cfg, zone=z, on_time=a, parcels=n)
                      for z, (a, n) in zone_on_time(log, tower.city).items()]
    return pd.DataFrame(rows), pd.DataFrame(zones)


def zone_table(zones):
    """On-time rate per delivery zone and configuration, and what risk-aware routing (C2 - C1)
    does to each zone: mean paired difference over the days with a 95% t-interval."""
    zones = zones[zones.parcels > 0].assign(rate=lambda d: d.on_time / d.parcels)
    out = []
    for z, g in zones.groupby("zone", sort=False):
        wide = g.pivot(index="day", columns="config", values="rate")
        r = dict(zone=z, parcels_per_day=g[g.config == "C0"].parcels.mean())
        for cfg in CONFIGS:
            r[cfg], r[f"{cfg} ±95%"], _ = mean_ci(wide[cfg])
        mean, half, _ = mean_ci(wide["C2"] - wide["C1"])
        r.update({"C2 - C1": mean, "ci_low": mean - half, "ci_high": mean + half})
        out.append(r)
    return pd.DataFrame(out)


def summarise(df):
    out = []
    for cfg in CONFIGS:
        g = df[df.config == cfg]
        r = {"config": cfg, "days": len(g)}
        for m in METRICS:
            mean, half, _ = mean_ci(g[m])
            r[m], r[f"{m} ±95%"] = mean, half
        out.append(r)
    return pd.DataFrame(out)


def paired(df, a, b):
    """Mean of (b - a) over matched days with a paired t 95% interval and p-value."""
    wide = {m: df.pivot(index="day", columns="config", values=m) for m in METRICS}
    rows = []
    for m in METRICS:
        diff = (wide[m][b] - wide[m][a]).to_numpy(dtype=float)
        mean, half, n = mean_ci(diff)
        p = st.ttest_rel(wide[m][b], wide[m][a]).pvalue if np.std(diff) > 0 else float("nan")
        rows.append(dict(comparison=f"{b} - {a}", metric=m, mean_diff=mean, ci_low=mean - half,
                         ci_high=mean + half, p_value=p, days=n))
    return pd.DataFrame(rows)
