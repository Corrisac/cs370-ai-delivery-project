"""Task 4 experiments: C0 / C1 / C2 over N_DAYS simulated days.

Days are paired: on day d every configuration faces the same world (weather,
events, cell delays, slips, rivals), so the differences C1 - C0 and C2 - C1
are measured on matched days. Paired t-intervals on those differences are
tighter than comparing the three means separately.
"""
import numpy as np
import pandas as pd
from scipy import stats as st

from delivery.control import CONFIGS
from delivery.partc import mean_ci

N_DAYS = 10
METRICS = ("on_time_rate", "route_cost", "interceptions", "delay_time", "late", "undelivered",
           "battery_waits", "slips")


def run_days(tower, days=range(N_DAYS)):
    rows = []
    for d in days:
        for cfg in CONFIGS:
            log = tower.run_day(cfg, d)
            rows.append(dict(day=d, config=cfg, parcels=log.parcels, on_time=log.on_time,
                             on_time_rate=log.on_time_rate, late=log.late, undelivered=log.undelivered,
                             route_cost=log.route_cost, interceptions=log.interceptions,
                             delay_time=log.delay_time, battery_waits=log.battery_waits, slips=log.slips,
                             reschedules=log.reschedules, trips=len(log.trips),
                             schedulers="; ".join(log.schedule_methods)))
    return pd.DataFrame(rows)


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
