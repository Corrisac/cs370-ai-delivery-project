"""Smart City Delivery Control Tower: dashboard (Task 4).

    streamlit run dashboard.py

Shows the map, routes, schedule, risk values, rival and the dispatcher for any
simulated day and configuration. Every screen carries the group stamp.
The dispatcher uses Groq if GROQ_API_KEY is set (environment or .env), and the
keyword rules otherwise.
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

from members import STAMP
from delivery.instance import load_city
from delivery.control import ControlTower, CONFIGS, SLOT_TIME, slot_evidence
from delivery.dispatcher import TESTS, Toolbox, make_dispatcher
from delivery.risk import STATES, zone_grid
from delivery.rival import RivalGame, play_game
from delivery.viz import plot_city, schedule_chart, stamp_figure

st.set_page_config(page_title="Delivery Control Tower", layout="wide")


@st.cache_resource
def system():
    city = load_city()
    tower = ControlTower(city)
    return city, tower, Toolbox(city, tower)


@st.cache_resource
def rival_game():
    return RivalGame(system()[0])


@st.cache_data(show_spinner="Simulating the day...")
def day_log(config, day):
    log = system()[1].run_day(config, day, record=True)
    return dict(log=log)


city, tower, toolbox = system()
st.title("Smart City Delivery Control Tower")
st.caption(STAMP)

with st.sidebar:
    st.caption(STAMP)
    st.header("Day")
    day = st.number_input("simulated day", 0, 99, 0)
    config = st.radio("configuration", CONFIGS, index=2,
                      captions=["OEL planner only", "+ CSP scheduling", "+ risk-aware costs"])
    st.markdown(f"**Instance** `{city.instance_id}` · {city.n}×{city.n} · fleet {city.project['fleet_size']} · "
                f"λ = {city.project['risk_lambda']}")
    st.markdown("**Disruptions**  \n" + "  \n".join(
        f"slot {d['slot']}: {d['type']} ({d['target']})" for d in city.project["disruptions"]))

log = day_log(config, int(day))["log"]
tab_day, tab_sched, tab_risk, tab_rival, tab_disp, tab_cmp = st.tabs(
    ["Day & map", "Schedule", "Risk", "Rival game", "Dispatcher", "Compare C0/C1/C2"])

# ------------------------------------------------------------------ day & map
with tab_day:
    st.caption(STAMP)
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("on time", f"{log.on_time}/{log.parcels} ({100 * log.on_time_rate:.0f}%)")
    c2.metric("late / undelivered", f"{log.late} / {log.undelivered}")
    c3.metric("route cost", f"{log.route_cost:.0f}")
    c4.metric("rival interceptions", log.interceptions)
    c5.metric("slips", log.slips)
    st.write("**Events:** " + (" · ".join(log.events) or "none"))
    st.write("**Schedulers used:** " + " · ".join(log.schedule_methods))
    slot = st.slider("slot", 0, city.project["horizon_slots"] - 1, 4)
    w = log.world
    st.write(f"Slot {slot}: weather **{STATES['weather'][w.weather[slot]]}**, rush hour **{w.rush[slot]}**, "
             f"events in **{[z for z, e in w.events[slot].items() if e] or 'no zone'}**, "
             f"tunnels **{'closed' if slot in log.day_obj.tunnel_closed else 'open'}**")
    trips = [t for t in log.trips if t["slot"] == slot]
    paths = {f"van {t['van']} ({t['parcels']}p)": t["path"] for t in trips}
    rivals = log.rival_tracks[slot] if slot < len(log.rival_tracks) else []
    for k, tr in enumerate(rivals):
        if len(paths) < 4:
            paths[f"rival {k + 1}"] = tr
    left, right = st.columns([3, 2])
    with left:
        fig = plot_city(city, dict(list(paths.items())[:4]), title=f"Day {day}, {config}, slot {slot}")
        st.pyplot(fig)
        plt.close(fig)
    with right:
        st.write("**Trips this slot**")
        st.dataframe(pd.DataFrame([{k: v for k, v in t.items() if k != "path"} for t in trips]), hide_index=True)
        st.write(f"A trip over {SLOT_TIME} time units spills into the next slot. "
                 "The map shows up to 4 routes; rival tracks in the remaining colours.")

# ------------------------------------------------------------------ schedule
with tab_sched:
    st.caption(STAMP)
    d = log.day_obj
    rows = [dict(slot=t["slot"], vehicle=t["van"], parcels=t["parcels"], classes="", tour_cost=t["cost"])
            for t in log.trips]
    rows += [dict(slot=c, vehicle=v, parcels=0, classes="CHARGING", tour_cost=0.0)
             for v, c in (log.charge or {}).items() if c is not None]
    table = pd.DataFrame(rows)
    if len(table):
        fig = schedule_chart(d, table, f"Trips driven on day {day} ({config}); cell = parcels and route cost")
        st.pyplot(fig)
        plt.close(fig)
    deliveries = pd.DataFrame([dict(parcel=pid, cell=str(d.parcels[pid].cell), cls=d.parcels[pid].cls,
                                    window=str(d.original_windows[pid]), delivered_slot=s, on_time=ok)
                               for pid, (s, ok) in log.deliveries.items()])
    st.dataframe(deliveries, hide_index=True, height=300)

# ------------------------------------------------------------------ risk
with tab_risk:
    st.caption(STAMP)
    a, b, c, e = st.columns(4)
    weather = a.selectbox("weather", ["(unknown)"] + STATES["weather"])
    rush = b.selectbox("rush hour", ["(unknown)", "yes", "no"])
    event_zone = c.selectbox("public event in", ["(none)"] + STATES["zone"])
    worn = e.selectbox("vehicle", ["(unknown)", "good", "worn"])
    ev = {k: v for k, v in (("weather", weather), ("rush_hour", rush), ("vehicle_condition", worn))
          if not v.startswith("(")}
    zev = {event_zone: {"public_event": "yes"}} if not event_zone.startswith("(") else None
    cm, zr = tower.risk.risk_cost_map(ev, zev)
    left, right = st.columns([2, 3])
    with left:
        st.dataframe(pd.DataFrame([dict(zone=z, p_delay=round(p, 3), cost_multiplier=round(1 + tower.risk.lam * p, 3))
                                   for z, p in zr.items()]), hide_index=True)
        st.write("Explaining away, P(van worn):")
        st.write({"prior": round(tower.risk.query("vehicle_condition")["worn"], 3),
                  "late": round(tower.risk.query("vehicle_condition", {"delay": "yes"})["worn"], 3),
                  "late + jammed": round(tower.risk.query("vehicle_condition",
                                                          {"delay": "yes", "congestion": "high"})["worn"], 3)})
    with right:
        fig, ax = plt.subplots(figsize=(6, 5))
        mult = np.full(cm.shape, np.nan)
        zones = zone_grid(city)
        for z, p in zr.items():
            mult[zones == z] = 1 + tower.risk.lam * p
        mult[~np.isfinite(cm)] = np.nan
        im = ax.imshow(mult, cmap="Reds", vmin=1, vmax=1 + tower.risk.lam)
        fig.colorbar(im, ax=ax, label="risk cost multiplier 1 + λ·P(delay)")
        ax.set_title("Risk-aware cost multiplier per cell")
        stamp_figure(fig)
        st.pyplot(fig)
        plt.close(fig)

# ------------------------------------------------------------------ rival game (Task 1)
with tab_rival:
    st.caption(STAMP)
    seed = st.number_input("game seed", 0, 999, 1)
    policy = st.radio("van policy", ["alphabeta", "minimax", "oel"], horizontal=True)
    game = rival_game()
    g = play_game(game, int(seed), policy=policy, record=True)
    st.write(f"Result **{g.result}** after {g.turns} rounds · delivered {g.delivered}/3 · slips {g.slips} · "
             f"searches {g.searches} · nodes {g.nodes}")
    fig = plot_city(city, {"our van": g.van_path, "rival": g.rival_path},
                    title=f"Task 1 game {seed}: {g.result} (slips boxed)", highlight=g.slip_cells)
    st.pyplot(fig)
    plt.close(fig)

# ------------------------------------------------------------------ dispatcher
with tab_disp:
    st.caption(STAMP)
    disp = make_dispatcher(toolbox)
    st.write(f"Dispatcher: **{disp.name}**" + ("" if disp.name.startswith("LLM") else
             " (set GROQ_API_KEY in the environment or .env to use the LLM)"))
    example = st.selectbox("example request", [""] + [t[0] for t in TESTS])
    request = st.text_input("request", value=example)
    if st.button("Send", type="primary") and request:
        with st.spinner("Thinking..."):
            out = disp.handle(request)
        for c in out["calls"]:
            ok = "✅ run" if c["executed"] else "⛔ blocked by the argument check"
            st.write(f"**{c['tool']}** `{json.dumps(c['args'])}`: {ok}")
            if c["problems"]:
                st.warning("; ".join(c["problems"]))
            if "result" in c:
                st.json(c["result"])
        st.info(out["answer"] or "(no answer)")

# ------------------------------------------------------------------ compare
with tab_cmp:
    st.caption(STAMP)
    try:
        st.dataframe(pd.read_csv("results/project/T4_configs.csv"), hide_index=True)
        st.dataframe(pd.read_csv("results/project/T4_paired_differences.csv"), hide_index=True)
        st.image("results/project/T4_configs.png")
    except FileNotFoundError:
        st.write("Run `python run_all.py task4` to produce the comparison over 10 days.")
