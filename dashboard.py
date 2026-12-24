"""Smart City Delivery Control Tower: dashboard (Task 4).

    streamlit run dashboard.py

Live replay of any simulated day (map, routes, rivals, slips, disruptions), the
fleet schedule, the risk network, a Task 1 rival game, the LLM dispatcher and
the C0/C1/C2 evidence. The group stamp is in the header and the footer of
every view. The dispatcher uses Groq if GROQ_API_KEY is set (environment or
.env) and the keyword rules otherwise.
"""
from pathlib import Path

import pandas as pd
import streamlit as st

from members import MEMBERS, STAMP
from settings import OVERRIDES
from delivery.instance import our_city
from delivery.control import ControlTower, CONFIGS
from delivery.dispatcher import TESTS, Toolbox, LLMDispatcher, RuleDispatcher, load_groq_key, GROQ_MODEL, GROQ_FALLBACK
from delivery.risk import STATES
from delivery.rival import DEFAULT_WEIGHTS, RivalGame, play_game
from ui import components as ui

st.set_page_config(page_title="Delivery Control Tower", page_icon="◆", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(f"<style>{ui.css()}</style>", unsafe_allow_html=True)


@st.cache_resource(show_spinner="Building the city, the CSP and the risk network…")
def system():
    city = our_city()                    # with the changes written in settings.py
    tower = ControlTower(city)
    return city, tower, Toolbox(city, tower)


@st.cache_resource
def rival_game():
    return RivalGame(system()[0])


@st.cache_resource(show_spinner="Simulating the day…")
def day_log(config, day, disrupted):
    return system()[1].run_day(config, day, record=True, disrupted=disrupted)


@st.cache_resource(show_spinner=False)
def day_summary(config, day, disrupted):
    return system()[1].run_day(config, day, disrupted=disrupted)


@st.cache_resource(show_spinner="Replaying the game…")
def game(seed, policy):
    return play_game(rival_game(), seed, policy=policy, w=tuned_weights(), record=True)


# results of `python run_all.py`; runs with changed parameters have their own folder
RESULTS = Path("results_viva" if OVERRIDES else "results") / "project"


def tuned_weights():
    """The evaluation weights tuned in Task 1 (the first weights if Task 1 has not been run)."""
    try:
        w = pd.read_csv(RESULTS / "T1_weights.csv")
        return dict(zip(w.feature, w.tuned, strict=True))
    except FileNotFoundError:
        return DEFAULT_WEIGHTS


city, tower, toolbox = system()
DEPTH = city.adversary_search_depth
CONFIG_WORDS = {"C0": "C0 · OEL planner", "C1": "C1 · + CSP", "C2": "C2 · + risk-aware"}
st.session_state.setdefault("day", 0)
st.session_state.setdefault("config", "C2")

# ------------------------------------------------------------------ header + day controls
hero = st.empty()
c1, c2, c3, c4 = st.columns([0.7, 2.75, 1.15, 1.9], gap="medium", vertical_alignment="bottom")
with c1:
    st.number_input("Day", 0, 99, key="day",
                    help="Same day number = same weather, events, delays, slip draws and rivals for every configuration.")
with c2:
    st.segmented_control("Configuration", CONFIGS, key="config", format_func=CONFIG_WORDS.get, selection_mode="single")
with c3:
    disrupted = st.toggle("Disruptions", value=True, key="disrupted")
with c4:
    st.markdown(ui.disruptions(city.project["disruptions"], disrupted), unsafe_allow_html=True)
day = int(st.session_state.day)
toolbox.today = day                      # the dispatcher reschedules the day on screen
config = st.session_state.config or "C2"
if OVERRIDES:
    st.markdown(f'<div class="ct-chip warn">changed for this run: {ui.E(str(OVERRIDES))}</div>', unsafe_allow_html=True)
hero.markdown(ui.hero(city, MEMBERS, day, config), unsafe_allow_html=True)
log = day_log(config, day, disrupted)
base = day_summary("C0", day, disrupted) if config != "C0" else None
st.markdown(ui.kpis(log, base), unsafe_allow_html=True)

tab_map, tab_sched, tab_risk, tab_rival, tab_disp, tab_cmp = st.tabs(
    ["01 — Live map", "02 — Schedule", "03 — Risk", "04 — Rival", "05 — Dispatcher", "06 — Evidence"])

# ------------------------------------------------------------------ 01 live map
with tab_map:
    st.markdown(ui.heading("The day,", "step by step",
                           "Every van with parcels leaves the depot, drives the tour the planner chose and comes back. "
                           "Rivals chase the nearest van at half speed. Press play (or space), drag the scrubber, or click a slot. "
                           "Hover any cell for its terrain and zone."), unsafe_allow_html=True)
    st.iframe(ui.citymap(ui.day_payload(city, log, start_slot=2)), height=720)
    methods = sorted({m.split(": ")[-1] for m in log.schedule_methods})
    solved = (f"all {len(log.schedule_methods)} schedules solved by {methods[0]}" if len(methods) == 1
              else "schedules solved by " + " / ".join(methods))
    st.markdown(
        f'<div style="display:flex;gap:.4rem;flex-wrap:wrap;margin-top:.8rem">'
        f'<span class="ct-chip">{solved}</span>'
        f'<span class="ct-chip">reschedules {log.reschedules}</span>'
        f'<span class="ct-chip">battery waits {log.battery_waits} · swaps on the road {log.battery_swaps}</span>'
        f'<span class="ct-chip">time lost to slow cells {log.delay_time:,.0f}</span></div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ 02 schedule
with tab_sched:
    st.markdown(ui.heading("Fleet schedule,", "as driven",
                           "Vans × slots. Each tile is one trip: parcels, route cost, and a bar for its driving time against the "
                           f"{log.slot_time:.0f}-unit slot (red where it spills into the next slot). Shaded columns are tunnel maintenance slots."),
                unsafe_allow_html=True)
    st.markdown(ui.schedule_grid(log, city), unsafe_allow_html=True)
    st.markdown("<div style='height:1.6rem'></div>", unsafe_allow_html=True)
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.markdown(ui.label("Deliveries per slot"), unsafe_allow_html=True)
        st.markdown(ui.delivery_bars(log, log.day_obj.horizon), unsafe_allow_html=True)
    with right:
        st.markdown(ui.label("Every parcel"), unsafe_allow_html=True)
        d = log.day_obj
        parcels = pd.DataFrame([dict(parcel=pid, cell=f"({d.parcels[pid].cell[0]}, {d.parcels[pid].cell[1]})",
                                     cls=d.parcels[pid].cls,
                                     window=f"{d.original_windows[pid][0]}–{d.original_windows[pid][1]}",
                                     slot=str(s) if s is not None else "—", status="on time" if ok else ("late" if s is not None else "missed"))
                                for pid, (s, ok) in sorted(log.deliveries.items())])
        st.dataframe(parcels, hide_index=True, height=280, width="stretch")

# ------------------------------------------------------------------ 03 risk
with tab_risk:
    st.markdown(ui.heading("Where delays", "are likely",
                           "Exact inference on the Task 3 Bayesian network. Set what you know; anything left unknown is averaged "
                           "over. The route planner multiplies each cell's cost by 1 + λ·P(delay)."), unsafe_allow_html=True)
    a, b = st.columns([1.1, 1], gap="medium")
    c, e = st.columns([1.6, 1], gap="medium")
    weather = a.segmented_control("Weather", ["unknown"] + STATES["weather"], default="unknown", key="rw")
    rush = b.segmented_control("Rush hour", ["unknown", "yes", "no"], default="unknown", key="rr")
    event_zone = c.segmented_control("Public event in", ["none"] + STATES["zone"], default="none", key="re",
                                     format_func=lambda z: ui.ZONE_WORD.get(z, z))
    worn = e.segmented_control("Vehicle", ["unknown", "good", "worn"], default="unknown", key="rv")
    ev = {k: v for k, v in (("weather", weather), ("rush_hour", rush), ("vehicle_condition", worn))
          if v and v != "unknown"}
    zev = {event_zone: {"public_event": "yes"}} if event_zone and event_zone != "none" else None
    _, zr = tower.risk.risk_cost_map(ev, zev)
    left, right = st.columns([1.25, 1], gap="large")
    with left:
        st.markdown(ui.risk_map(city, zr, tower.risk.lam), unsafe_allow_html=True)
    with right:
        st.markdown(ui.label("P(delay) by zone"), unsafe_allow_html=True)
        st.markdown(ui.risk_bars(zr, tower.risk.lam), unsafe_allow_html=True)
        st.markdown("<div style='height:1.4rem'></div>" + ui.label("Explaining away · P(van is worn)"),
                    unsafe_allow_html=True)
        q = tower.risk.query
        st.markdown(ui.story([
            ("Prior", f"{100 * q('vehicle_condition')['worn']:.0f}%", "Before anything is seen."),
            ("Trip was late", f"{100 * q('vehicle_condition', {'delay': 'yes'})['worn']:.0f}%",
             "A worn van is one way to be late."),
            ("…in a jam", f"{100 * q('vehicle_condition', {'delay': 'yes', 'congestion': 'high'})['worn']:.0f}%",
             "Congestion explains the delay, so the van is cleared."),
        ]), unsafe_allow_html=True)

# ------------------------------------------------------------------ 04 rival game
with tab_rival:
    st.markdown(ui.heading("One van,", "one rival",
                           f"Task 1. Our van plans with depth-{DEPTH} Alpha-Beta (or Minimax, or the plain OEL route) against an "
                           "interceptor that moves every second round. "
                           f"Slips are the {city.slip_probability:.0%} chance of stepping somewhere else."),
                unsafe_allow_html=True)
    a, b, _ = st.columns([1, 2.2, 2.4])
    seed = a.number_input("Game seed", 0, 999, 1)
    policy = b.segmented_control("Van policy", ["alphabeta", "minimax", "oel"], default="alphabeta", key="pol",
                                 format_func={"alphabeta": f"Alpha-Beta d={DEPTH}", "minimax": f"Minimax d={DEPTH}",
                                              "oel": "OEL route"}.get)
    g = game(int(seed), policy or "alphabeta")
    st.iframe(ui.citymap(ui.game_payload(city, g)), height=740)

# ------------------------------------------------------------------ 05 dispatcher
with tab_disp:
    has_key = bool(load_groq_key())
    st.markdown(ui.heading("Ask the", "dispatcher",
                           "Plain-language requests go to an LLM that may call four tools: plan_route, simulate, reschedule, "
                           "query_risk. Every argument is checked against the instance before a tool runs; a failed check "
                           "blocks the call and is shown here."), unsafe_allow_html=True)
    engines = ["LLM", "Rules"] if has_key else ["Rules"]
    a, b = st.columns([1.4, 3])
    engine = a.segmented_control("Engine", engines, default=engines[0], key="eng",
                                 format_func={"LLM": f"LLM · {GROQ_MODEL.split('/')[-1]}", "Rules": "Rules · offline"}.get)
    if not has_key:
        b.markdown('<div class="ct-chip warn" style="margin-top:1.7rem">Set GROQ_API_KEY in .env to enable the LLM</div>',
                   unsafe_allow_html=True)
    pick = st.pills("Try one of the 10 test requests", [t[0] for t in TESTS], key="pick")
    with st.form("ask", clear_on_submit=True, border=False):
        f1, f2 = st.columns([6, 1])
        text = f1.text_input("Request", value=pick or "", label_visibility="collapsed",
                             placeholder="e.g. Van 1 just broke down at slot 4. Fix the schedule.")
        sent = f2.form_submit_button("Send ↗", type="primary", width="stretch")
    history = st.session_state.setdefault("history", [])
    if sent and text.strip():
        disp = LLMDispatcher(toolbox, fallback=GROQ_FALLBACK) if engine == "LLM" and has_key else RuleDispatcher(toolbox)
        with st.spinner("Choosing a tool and checking its arguments…"):
            try:
                out = disp.handle(text.strip())
            except Exception as exc:                       # network / quota: show it, keep the page alive
                out = dict(answer=f"The LLM call failed ({exc.__class__.__name__}). Try the offline rules engine.",
                           calls=[])
        label_ = f"LLM · {disp.model.split('/')[-1]}" if isinstance(disp, LLMDispatcher) else "Rules · offline"
        history.insert(0, dict(request=text.strip(), out=out, engine=label_))
    for h in history[:6]:
        st.markdown(ui.trace(h), unsafe_allow_html=True)
    if not history:
        st.markdown('<div class="ct-card" style="color:var(--ink2)">No requests yet. Pick a test above or type your own.</div>',
                    unsafe_allow_html=True)

# ------------------------------------------------------------------ 06 evidence
with tab_cmp:
    st.markdown(ui.heading("Does each layer", "earn its place?",
                           "C0, C1 and C2 on the same simulated days. Dots are means, lines 95% t-intervals. Below: paired differences "
                           "on matched days; a filled square means the interval excludes zero."), unsafe_allow_html=True)
    try:
        summary = pd.read_csv(RESULTS / "T4_configs.csv")
        diffs = pd.read_csv(RESULTS / "T4_paired_differences.csv")
        M = ["on_time_rate", "route_cost", "interceptions", "delay_time"]
        T = ["On-time rate", "Route cost", "Rival interceptions", "Time lost to slow cells"]
        st.markdown(ui.label(f"Means over {int(summary.days.iloc[0])} days") + ui.ci_dots(summary, M, T, [True, False, False, False]),
                    unsafe_allow_html=True)
        st.markdown("<div style='height:1.2rem'></div>" + ui.label("Paired differences") + ui.forest(diffs, M, T),
                    unsafe_allow_html=True)
        try:
            zones = pd.read_csv(RESULTS / "T4_zones.csv")
            st.markdown("<div style='height:1.2rem'></div>" + ui.label("On-time rate by delivery zone")
                        + ui.zone_rates(zones), unsafe_allow_html=True)
        except FileNotFoundError:
            pass
        try:
            ds = pd.read_csv(RESULTS / "T4_dispatcher_summary.csv")
            st.markdown("<div style='height:1.2rem'></div>" + ui.label("Dispatcher on the 10 test requests"),
                        unsafe_allow_html=True)
            st.markdown(ui.dispatcher_scores(ds), unsafe_allow_html=True)
        except FileNotFoundError:
            pass
    except FileNotFoundError:
        st.info("Run `python run_all.py task4` to produce the comparison.")

st.markdown(ui.footer(STAMP), unsafe_allow_html=True)
