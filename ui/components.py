"""HTML / SVG building blocks of the dashboard (dark theme, one accent, validated data colours)."""
import html
import json
from pathlib import Path

import numpy as np

from delivery.risk import STATES, zone_grid
from oel_instance import TERRAINS

UI = Path(__file__).resolve().parent
VAN = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"]   # categorical, validated on the dark surface
RIVAL = "#dc3c3d"
TERRAIN_DARK = {"road": "#24272d", "grass": "#1a221d", "mud": "#271f1a", "ford": "#161e28"}
WEATHER_WORD = {"clear": "Clear", "rain": "Rain", "storm": "Storm"}
ZONE_WORD = {"centre": "centre", "north": "north", "south": "south", "east_west": "east–west"}
ZONE_ANCHOR = {"centre": (13.6, 10.5), "north": (2, 10.5), "south": (19, 10.5), "east_west": (10.5, 2.4)}
E = html.escape


def van_colour(v):
    return VAN[v % len(VAN)]


def css():
    return (UI / "style.css").read_text(encoding="utf-8")


def _jsonable(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, tuple):
        return list(o)
    raise TypeError(type(o))


def _base(city):
    return dict(
        n=city.n, grid=city.grid.tolist(), zones=zone_grid(city).tolist(),
        terrain=[{"name": "blocked", "color": "#08090b", "cost": "–"}] + [
            {"name": t, "color": TERRAIN_DARK[t], "cost": city.terrain_cost[t]} for t in TERRAINS],
        tunnels=[[list(a), list(b)] for a, b in city.tunnels], stops=[list(s) for s in city.stops],
        ice=list(city.ice_cream_stop) if city.ice_cream_stop else None, depot=list(city.start))


def citymap(payload):
    tpl = (UI / "citymap.html").read_text(encoding="utf-8")
    return tpl.replace("__DATA__", json.dumps(payload, default=_jsonable))


# ------------------------------------------------------------------ day replay payload

def day_payload(city, log, start_slot=0, autoplay=False):
    w, d = log.world, log.day_obj
    dis = {x["slot"]: x for x in log.disruptions}
    broken_from = {x["target"]: x["slot"] for x in log.disruptions if x["type"] == "vehicle_breakdown"}
    slots = []
    for t, rec in enumerate(log.frames):
        weather = STATES["weather"][w.weather[t]]
        events = [z for z, e in w.events[t].items() if e]
        swarm = len(log.rival_tracks[t]) > 1 if t < len(log.rival_tracks) else False
        closed = t in d.tunnel_closed
        trips = [dict(van=x["van"], parcels=x["parcels"], cost=x["cost"], time=float(x["time"]))
                 for x in log.trips if x["slot"] == t]
        alerts = [dict(text=E(e.split(": ", 1)[1].capitalize())) for e in log.events if e.startswith(f"slot {t}:")]
        broken = [v for v, s0 in broken_from.items() if s0 < t]
        if broken:
            alerts.append(dict(kind="info", text=f"Van {', '.join(map(str, broken))} out of service since slot {broken_from[broken[0]]}"))
        glyphs = []
        if t in dis:
            glyphs.append(RIVAL)
        if events:
            glyphs.append("#fbb315")
        labels = [dict(text=f"EVENT · {ZONE_WORD[z].upper()}", r=ZONE_ANCHOR[z][0], c=ZONE_ANCHOR[z][1]) for z in events
                  if not (swarm and z == "centre")]
        if swarm:
            labels.append(dict(text="RIVAL SWARM · CENTRE", r=7.4, c=10.5, swarm=True))
        frames = [dict(v={str(k): list(p) for k, p in f["vans"].items()}, r=[list(p) for p in f["rivals"]])
                  for f in rec["frames"]]
        van_ids = sorted({int(k) for f in frames for k in f["v"]})
        tip = f"slot {t} · {weather}{' · rush hour' if w.rush[t] else ''}{' · tunnels closed' if closed else ''}" + \
              (f" · {dis[t]['type'].replace('_', ' ')}" if t in dis else "")
        slots.append(dict(
            title=f"{WEATHER_WORD[weather]}<em>{' · rush' if w.rush[t] else ''}</em>",
            corner=f"Slot {t:02d} <em>· {len(trips)} trip{'s' if len(trips) != 1 else ''}</em>",
            cond=[("weather", WEATHER_WORD[weather]), ("rush hour", "yes" if w.rush[t] else "no"),
                  ("events", ", ".join(ZONE_WORD[z] for z in events) or "none"),
                  ("tunnels", "closed" if closed else "open")],
            alerts=alerts, trips=trips, frames=frames, van_ids=[v for v in van_ids],
            marks=[dict(step=m["step"], kind=m["kind"], cell=list(m["cell"]), van=m["van"]) for m in rec["marks"]],
            event_zones=events, swarm_zones=["centre"] if swarm else [], zone_labels=labels,
            tunnels_closed=closed, glyphs=glyphs, tip=tip))
    p = _base(city)
    p.update(mode="day", slots=slots, start_slot=start_slot, slot_time=log.slot_time, speeds=[6, 14, 30], autoplay=autoplay,
             corner_label=f"Day {log.day} · {log.config}",
             vans=[dict(id=v, name=f"van {v}") for v in range(city.project["fleet_size"])])
    return p


def game_payload(city, game_log):
    frames, marks = [], []
    slips = set(map(tuple, game_log.slip_cells))
    seen = set()
    for k, st in enumerate(game_log.states):
        van, rival, mask, fuel = st[0], st[1], st[2], st[3]
        frames.append(dict(v={"0": list(van)}, r=[list(rival)],
                           info={"round": k, "delivered": f"{bin(mask).count('1')} / {len(city.stops)}",
                                 "fuel left": f"{fuel:.0f}", "van": f"({van[0]}, {van[1]})",
                                 "rival": f"({rival[0]}, {rival[1]})"}))
        if tuple(van) in slips and tuple(van) not in seen:
            seen.add(tuple(van))
            marks.append(dict(step=k, kind="slip", cell=list(van), van=0))
        if k and bin(mask).count("1") > bin(game_log.states[k - 1][2]).count("1"):
            marks.append(dict(step=k, kind="drop", cell=list(van), van=0))
    if game_log.van_path and frames and list(game_log.van_path[-1]) != frames[-1]["v"]["0"]:
        van, rival = game_log.van_path[-1], game_log.rival_path[-1]          # the final move (not a search state)
        frames.append(dict(v={"0": list(van)}, r=[list(rival)],
                           info={"round": len(frames), "delivered": f"{game_log.delivered} / {len(city.stops)}",
                                 "fuel left": f"{game_log.fuel_left:.0f}", "van": f"({van[0]}, {van[1]})",
                                 "rival": f"({rival[0]}, {rival[1]})"}))
        prev = int(frames[-2]["info"]["delivered"].split(" /")[0])
        if game_log.delivered > prev:
            marks.append(dict(step=len(frames) - 1, kind="drop", cell=list(van), van=0))
    if game_log.result == "loss" and frames:
        marks.append(dict(step=len(frames) - 1, kind="catch", cell=frames[-1]["r"][0], van=0))
    res = {"win": "Delivered", "loss": "Caught", "draw": "Out of fuel"}.get(game_log.result, game_log.result)
    p = _base(city)
    p.update(mode="game", start_slot=0, slot_time=240, speeds=[4, 8, 16], autoplay=True,
             corner_label="Task 1 · van vs rival",
             vans=[dict(id=0, name="our van")],
             slots=[dict(title=f"{res}<em> · {game_log.turns} rounds</em>", corner=f"{res} <em>in {game_log.turns}</em>",
                         cond=[("result", game_log.result), ("delivered", f"{game_log.delivered} / {len(city.stops)}"),
                               ("slips", game_log.slips), ("searches", game_log.searches)],
                         alerts=[], kv=True, frames=frames, van_ids=[0], marks=marks,
                         event_zones=[], swarm_zones=[], zone_labels=[], tunnels_closed=False, glyphs=[], tip="")])
    return p


# ------------------------------------------------------------------ page pieces

def hero(city, stamp_members, day, config):
    names = " · ".join(f"<b>{E(n)}</b> {E(i)}" for n, i in stamp_members)
    return f"""
<div class="ct-hero">
  <div>
    <div class="ct-kicker"><span class="dot"></span><span>CS-370 · Semester project</span><span>Instance {E(city.instance_id)}</span><span>Live simulation</span></div>
    <div class="ct-title">Delivery control <em>tower</em></div>
    <div class="ct-stamp">{names}</div>
  </div>
  <div class="ct-meta">
    <div>City<b>{city.n} × {city.n}</b></div><div>Fleet<b>{city.project['fleet_size']} vans</b></div><div>Parcels<b>{city.project['parcels_per_day']}/day</b></div>
    <div>Slots<b>{city.project['horizon_slots']}</b></div><div>Risk <span style="text-transform:none">λ</span><b>{city.project['risk_lambda']}</b></div><div>Showing<b>Day {day} · {config}</b></div>
  </div>
</div>"""


def label(text):
    return f'<div class="ct-label">{E(text)}</div>'


def heading(title, em="", lede=""):
    return (f'<div class="ct-h">{E(title)} <em>{E(em)}</em></div>' +
            (f'<div class="ct-lede">{lede}</div>' if lede else ""))


def kpis(log, base, base_name="C0"):
    """Five headline numbers with the change against the baseline configuration on the same day."""
    def delta(cur, ref, fmt, better_low=False, unit=""):
        if base is None or log.config == base_name:
            return '<span>baseline</span>'
        d = cur - ref
        if abs(d) < 1e-9:
            return f'<span>= {base_name}</span>'
        good = (d < 0) == better_low
        arrow = "▲" if d > 0 else "▼"
        return f'<span class="{"up" if good else "down"}">{arrow} {fmt(abs(d))}{unit}</span><span>vs {base_name}</span>'
    b = base or log
    rate = 100 * log.on_time_rate
    tiles = [
        ("On time", f"{rate:.0f}<small>%</small>", delta(rate, 100 * b.on_time_rate, lambda x: f"{x:.0f}", unit=" pts"), rate),
        ("Late or missed", f"{log.late + log.undelivered}<small>{log.late} late · {log.undelivered} missed</small>", delta(log.late + log.undelivered, b.late + b.undelivered, lambda x: f"{x:.0f}", True), None),
        ("Route cost", f"{log.route_cost:,.0f}", delta(log.route_cost, b.route_cost, lambda x: f"{x:,.0f}", True), None),
        ("Interceptions", f"{log.interceptions}", delta(log.interceptions, b.interceptions, lambda x: f"{x:.0f}", True), None),
        ("Slips", f"{log.slips}", delta(log.slips, b.slips, lambda x: f"{x:.0f}", True), None),
    ]
    cells = "".join(
        f'<div class="ct-kpi"><div class="k">{k}</div><div class="v">{v}</div><div class="d">{d}</div>'
        + (f'<div class="bar"><i style="width:{bar:.0f}%"></i></div>' if bar is not None else "") + "</div>"
        for k, v, d, bar in tiles)
    return f'<div class="ct-kpis">{cells}</div>'


# ------------------------------------------------------------------ schedule

def schedule_grid(log, city):
    d = log.day_obj
    H, F = d.horizon, d.fleet
    broken = {x["target"]: x["slot"] for x in log.disruptions if x["type"] == "vehicle_breakdown"}
    dis = {x["slot"]: x["type"].replace("_", " ") for x in log.disruptions}
    trips = {(t["van"], t["slot"]): t for t in log.trips}
    charged, limit = set(log.charges), log.slot_time
    head = "".join(
        f'<div class="sh{" closed" if t in d.tunnel_closed else ""}"><b>{t:02d}</b>'
        f'<span>{"tunnels shut" if t in d.tunnel_closed else "&nbsp;"}</span>'
        f'{f"<em>{E(dis[t])}</em>" if t in dis else ""}</div>' for t in range(H))
    rows = ""
    for v in range(F):
        cells = ""
        for t in range(H):
            cls = "closed" if t in d.tunnel_closed else ""
            if v in broken and t >= broken[v]:
                cells += f'<div class="sc out {cls}" title="van {v} broken down"><span>out</span></div>'
                continue
            tr = trips.get((v, t))
            if tr:
                over = tr["time"] > limit
                w = min(100, tr["time"] / limit * 100)
                cells += (f'<div class="sc trip {cls}" style="--c:{van_colour(v)}" title="van {v}, slot {t}: {tr["parcels"]} parcels, '
                          f'route cost {tr["cost"]:.0f}, time {tr["time"]:.0f} of {limit:.0f}">'
                          f'<b>{tr["parcels"]}</b><span>cost {tr["cost"]:.0f}</span>'
                          f'<i class="{"over" if over else ""}" style="width:{w:.0f}%"></i></div>')
            elif (v, t) in charged:
                cells += f'<div class="sc charge {cls}" title="van {v} charges in slot {t}"><span>⚡ charge</span></div>'
            else:
                cells += f'<div class="sc {cls}"></div>'
        rows += f'<div class="sv"><i style="background:{van_colour(v)}"></i>VAN {v}</div>{cells}'
    return f"""
<style>
.sg{{display:grid;grid-template-columns:86px repeat({H},1fr);gap:5px;font-family:var(--mono)}}
.sh{{font-size:10px;color:var(--ink3);letter-spacing:.08em;padding:0 2px 6px;text-transform:uppercase;min-height:46px}}
.sh b{{display:block;color:var(--ink);font-size:13px;font-weight:500;letter-spacing:0}}
.sh span{{display:block;font-size:9px}} .sh em{{display:block;font-style:normal;color:#f19a9a;font-size:9px}}
.sv{{display:flex;align-items:center;gap:8px;font-size:11px;color:var(--ink2);letter-spacing:.06em}}
.sv i{{width:9px;height:9px;border-radius:50%}}
.sc{{height:62px;border-radius:9px;border:1px solid var(--line);background:var(--panel);position:relative;overflow:hidden;padding:8px 9px;transition:transform .15s,border-color .15s}}
.sc.closed{{background-image:repeating-linear-gradient(135deg,transparent 0 6px,rgba(255,255,255,.03) 6px 7px)}}
.sc.trip{{background:color-mix(in srgb,var(--c) 14%,var(--panel));border-color:color-mix(in srgb,var(--c) 45%,transparent)}}
.sc.trip:hover{{transform:translateY(-2px);border-color:var(--c)}}
.sc b{{display:block;font-family:var(--sans);font-size:22px;font-weight:500;letter-spacing:-.04em;line-height:1;color:var(--ink)}}
.sc span{{font-size:9.5px;color:var(--ink2);letter-spacing:.03em}}
.sc i{{position:absolute;left:0;bottom:0;height:3px;background:var(--c)}}
.sc i.over{{background:linear-gradient(90deg,var(--c) 80%,var(--critical))}}
.sc.charge{{border-color:rgba(212,255,58,.35);background:rgba(212,255,58,.05)}} .sc.charge span{{color:var(--signal)}}
.sc.out{{background:repeating-linear-gradient(135deg,rgba(220,60,61,.06) 0 6px,transparent 6px 12px);border-color:rgba(220,60,61,.3)}} .sc.out span{{color:#f19a9a;text-transform:uppercase;letter-spacing:.12em}}
</style>
<div class="sg"><div></div>{head}{rows}</div>"""


def delivery_bars(log, horizon):
    """Parcels delivered per slot, split on time / late (status colours with labels)."""
    on = [0] * horizon
    late = [0] * horizon
    for s, ok in log.deliveries.values():
        if s is None:
            continue
        s = min(s, horizon - 1)
        (on if ok else late)[s] += 1
    W, Hh, pad, bw = 760, 190, 28, 0.42
    top = max(1, max(a + b for a, b in zip(on, late)))
    step = (W - 2 * pad) / horizon
    sy = (Hh - 46) / top
    bars = ""
    for t in range(horizon):
        x = pad + t * step + step * (1 - bw) / 2
        y0 = Hh - 26
        h1, h2 = on[t] * sy, late[t] * sy
        tip = f"slot {t}: {on[t]} on time, {late[t]} late"
        if on[t]:
            bars += f'<rect x="{x:.1f}" y="{y0 - h1:.1f}" width="{step * bw:.1f}" height="{h1:.1f}" rx="3" fill="#0aac23"><title>{tip}</title></rect>'
        if late[t]:
            bars += f'<rect x="{x:.1f}" y="{y0 - h1 - h2 - (2 if on[t] else 0):.1f}" width="{step * bw:.1f}" height="{h2:.1f}" rx="3" fill="#dc3c3d"><title>{tip}</title></rect>'
        tot = on[t] + late[t]
        if tot:
            bars += f'<text x="{x + step * bw / 2:.1f}" y="{y0 - h1 - h2 - 7:.1f}" text-anchor="middle" font-size="10" fill="#a19d94" font-family="JetBrains Mono">{tot}</text>'
        bars += f'<text x="{x + step * bw / 2:.1f}" y="{Hh - 8}" text-anchor="middle" font-size="10" fill="#8a867e" font-family="JetBrains Mono">{t:02d}</text>'
    return f"""<svg viewBox="0 0 {W} {Hh}" width="100%" style="display:block">
<line x1="{pad}" x2="{W - pad}" y1="{Hh - 26}" y2="{Hh - 26}" stroke="#2e323a"/>{bars}</svg>
<div style="display:flex;gap:16px;font-family:var(--mono);font-size:11px;color:var(--ink2);margin-top:4px">
<span><span style="display:inline-block;width:9px;height:9px;border-radius:2px;background:#0aac23;margin-right:6px"></span>✓ on time</span>
<span><span style="display:inline-block;width:9px;height:9px;border-radius:2px;background:#dc3c3d;margin-right:6px"></span>✕ late</span></div>"""


# ------------------------------------------------------------------ risk

def _ramp(p, lo=1.0, hi=2.2):
    """Sequential (one hue, orange) for the dark surface: dark = low multiplier, bright = high."""
    a = np.array([0x22, 0x1c, 0x18]); b = np.array([0xff, 0x9a, 0x5c])
    x = float(np.clip((p - lo) / (hi - lo), 0, 1))
    c = (a + (b - a) * x).astype(int)
    return "#%02x%02x%02x" % tuple(c)


def risk_map(city, zone_risk, lam):
    z = zone_grid(city)
    C = 22
    n = city.n
    cells = ""
    for r in range(n):
        for c in range(n):
            if city.grid[r, c] < 0:
                cells += f'<rect x="{c * C + .5}" y="{r * C + .5}" width="{C - 1}" height="{C - 1}" rx="2" fill="#08090b"/>'
                continue
            m = 1 + lam * zone_risk[z[r, c]]
            cells += (f'<rect x="{c * C + .5}" y="{r * C + .5}" width="{C - 1}" height="{C - 1}" rx="2" fill="{_ramp(m)}">'
                      f'<title>({r}, {c}) · {ZONE_WORD[z[r, c]]} · P(delay) {zone_risk[z[r, c]]:.3f} · cost ×{m:.2f}</title></rect>')
    labels = ""
    for zn, (rr, cc) in ZONE_ANCHOR.items():
        p = zone_risk[zn]
        labels += (f'<g transform="translate({cc * C + C / 2},{rr * C + C / 2})"><rect x="-46" y="-19" width="92" height="38" rx="8" fill="rgba(11,12,14,.82)" stroke="#2e323a"/>'
                   f'<text y="-4" text-anchor="middle" font-family="JetBrains Mono" font-size="8.5" letter-spacing="1.2" fill="#a19d94">{ZONE_WORD[zn].upper()}</text>'
                   f'<text y="12" text-anchor="middle" font-family="Inter Tight" font-size="14" font-weight="500" fill="#ece9e2">{100 * p:.1f}%</text></g>')
    s = city.start
    depot = f'<rect x="{s[1] * C + 3}" y="{s[0] * C + 3}" width="{C - 6}" height="{C - 6}" rx="4" fill="none" stroke="#d4ff3a" stroke-width="1.5"/>'
    stops = "".join(f'<circle cx="{c * C + C / 2}" cy="{r * C + C / 2}" r="7" fill="#ece9e2" stroke="#0b0c0e" stroke-width="2"/>'
                    f'<text x="{c * C + C / 2}" y="{r * C + C / 2 + 3.5}" text-anchor="middle" font-size="9" font-weight="600" font-family="Inter Tight" fill="#0b0c0e">{i + 1}</text>'
                    for i, (r, c) in enumerate(city.stops))
    grad = "".join(f'<stop offset="{i / 10}" stop-color="{_ramp(1 + 1.2 * i / 10)}"/>' for i in range(11))
    W = n * C
    return f"""<svg viewBox="-4 -4 {W + 8} {W + 58}" width="100%" style="display:block;max-height:640px">
<defs><linearGradient id="rg">{grad}</linearGradient></defs>{cells}{depot}{stops}{labels}
<rect x="0" y="{W + 20}" width="{W * .55}" height="8" rx="4" fill="url(#rg)"/>
<text x="0" y="{W + 44}" font-family="JetBrains Mono" font-size="10" fill="#8a867e">×1.00</text>
<text x="{W * .55}" y="{W + 44}" text-anchor="end" font-family="JetBrains Mono" font-size="10" fill="#8a867e">×{1 + lam:.2f}</text>
<text x="{W}" y="{W + 30}" text-anchor="end" font-family="JetBrains Mono" font-size="10" fill="#a19d94" letter-spacing="1">COST MULTIPLIER 1 + λ·P(DELAY)</text></svg>"""


def risk_bars(zone_risk, lam):
    rows = ""
    for z, p in sorted(zone_risk.items(), key=lambda kv: -kv[1]):
        rows += f"""<div style="display:grid;grid-template-columns:96px 1fr 120px;gap:14px;align-items:center;padding:11px 0;border-top:1px solid var(--line)">
<span style="font-family:var(--mono);font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink2)">{ZONE_WORD[z]}</span>
<div style="height:6px;border-radius:4px;background:var(--line);position:relative"><div style="position:absolute;inset:0 auto 0 0;width:{100 * p:.1f}%;border-radius:4px;background:{_ramp(1 + lam * p)}"></div></div>
<span style="text-align:right;font-variant-numeric:tabular-nums"><b style="font-size:20px;font-weight:500;letter-spacing:-.03em">{100 * p:.1f}%</b>
<span style="font-family:var(--mono);font-size:10px;color:var(--ink3);margin-left:6px">×{1 + lam * p:.2f}</span></span></div>"""
    return f'<div>{rows}</div>'


def story(steps):
    """A row of numbered cards: (label, value, caption)."""
    cards = ""
    for i, (lab, val, cap) in enumerate(steps):
        arrow = '<div style="align-self:center;color:var(--ink3);font-family:var(--mono)">→</div>' if i else ""
        cards += arrow + f"""<div class="ct-card" style="flex:1"><div style="font-family:var(--mono);font-size:10px;letter-spacing:.14em;color:var(--ink3);text-transform:uppercase">{lab}</div>
<div style="font-size:34px;font-weight:500;letter-spacing:-.05em;margin:.35rem 0 .2rem">{val}</div><div style="color:var(--ink2);font-size:13px;line-height:1.45">{cap}</div></div>"""
    return f'<div style="display:flex;gap:12px;align-items:stretch">{cards}</div>'


# ------------------------------------------------------------------ evidence charts

def ci_dots(summary, metrics, titles, higher_better):
    """Small multiples: one panel per metric, a dot (mean) and a 95% interval per configuration."""
    panels = ""
    for m, title, hb in zip(metrics, titles, higher_better):
        lo = min(summary[m] - summary[f"{m} ±95%"])
        hi = max(summary[m] + summary[f"{m} ±95%"])
        span = hi - lo or 1
        lo, hi = lo - span * .15, hi + span * .15
        W, rowh, left, right = 560, 44, 44, 20
        sx = lambda v: left + (v - lo) / (hi - lo) * (W - left - right)
        best = summary.loc[summary[m].idxmax() if hb else summary[m].idxmin(), "config"]
        rows = ""
        for i, r in summary.reset_index(drop=True).iterrows():
            y = 18 + i * rowh
            a, b, c = sx(r[m] - r[f"{m} ±95%"]), sx(r[m]), sx(r[m] + r[f"{m} ±95%"])
            ink = "#ece9e2" if r["config"] == best else "#8d8a83"
            fmt = (lambda v: f"{v:.3f}") if r[m] < 2 else (lambda v: f"{v:,.0f}") if r[m] > 100 else (lambda v: f"{v:.1f}")
            rows += (f'<g><title>{r["config"]}: {fmt(r[m])} ± {fmt(r[f"{m} ±95%"])} (95% CI, {int(r["days"])} days)</title>'
                     f'<rect x="0" y="{y - 16}" width="{W}" height="{rowh - 4}" fill="transparent"/>'
                     f'<text x="0" y="{y + 4}" font-family="JetBrains Mono" font-size="11" fill="{ink}">{r["config"]}</text>'
                     f'<line x1="{a:.1f}" x2="{c:.1f}" y1="{y}" y2="{y}" stroke="{ink}" stroke-width="2" stroke-linecap="round" opacity=".55"/>'
                     f'<circle cx="{b:.1f}" cy="{y}" r="5.5" fill="{ink}" stroke="#111316" stroke-width="2"/>'
                     f'<text x="{b:.1f}" y="{y - 9}" text-anchor="middle" font-family="JetBrains Mono" font-size="10" fill="{ink}">{fmt(r[m])}</text></g>')
        H = 18 + len(summary) * rowh
        panels += f"""<div class="ct-card"><div style="font-family:var(--mono);font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:var(--ink3);display:flex;justify-content:space-between;gap:1rem">
<span style="color:var(--ink2)">{E(title)}</span><span>{'↑ higher' if hb else '↓ lower'} is better</span></div>
<svg viewBox="0 -6 {W} {H}" width="100%" style="display:block;margin-top:10px">{rows}</svg></div>"""
    return f'<div style="display:grid;grid-template-columns:repeat(2,1fr);gap:12px">{panels}</div>'


def forest(diffs, metrics, titles):
    """Paired differences with 95% intervals against a zero line, one panel per metric."""
    panels = ""
    for m, title in zip(metrics, titles):
        sub = diffs[diffs.metric == m].reset_index(drop=True)
        lo, hi = min(sub.ci_low.min(), 0), max(sub.ci_high.max(), 0)
        span = hi - lo or 1
        lo, hi = lo - span * .12, hi + span * .12
        W, rowh, left, right = 560, 40, 76, 16
        sx = lambda v: left + (v - lo) / (hi - lo) * (W - left - right)
        H = 14 + len(sub) * rowh
        rows = f'<line x1="{sx(0):.1f}" x2="{sx(0):.1f}" y1="0" y2="{H - 10}" stroke="#8a867e" stroke-dasharray="2 3"/>'
        for i, r in sub.iterrows():
            y = 16 + i * rowh
            sig = r.ci_low > 0 or r.ci_high < 0
            ink = "#ece9e2" if sig else "#8a867e"
            fmt = (lambda v: f"{v:+.3f}") if abs(r.mean_diff) < 2 else (lambda v: f"{v:+,.0f}") if abs(r.mean_diff) > 100 else (lambda v: f"{v:+.1f}")
            rows += (f'<g><title>{r.comparison}: {fmt(r.mean_diff)} [{fmt(r.ci_low)}, {fmt(r.ci_high)}], p = {r.p_value:.3f}</title>'
                     f'<rect x="0" y="{y - 15}" width="{W}" height="{rowh - 4}" fill="transparent"/>'
                     f'<text x="0" y="{y + 4}" font-family="JetBrains Mono" font-size="11" fill="{ink}">{r.comparison.replace(" - ", " − ")}</text>'
                     f'<line x1="{sx(r.ci_low):.1f}" x2="{sx(r.ci_high):.1f}" y1="{y}" y2="{y}" stroke="{ink}" stroke-width="2" stroke-linecap="round"/>'
                     f'<rect x="{sx(r.mean_diff) - 4.5:.1f}" y="{y - 4.5}" width="9" height="9" rx="1.5" fill="{ink if sig else "#111316"}" stroke="{ink}" stroke-width="1.6"/>'
                     f'<text x="{W}" y="{y - 8}" text-anchor="end" font-family="JetBrains Mono" font-size="9.5" fill="{ink}">{fmt(r.mean_diff)}{" ✓" if sig else ""}</text></g>')
        panels += f"""<div class="ct-card"><div style="font-family:var(--mono);font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:var(--ink2)">{E(title)}</div>
<svg viewBox="0 0 {W} {H}" width="100%" style="display:block;margin-top:10px">{rows}</svg></div>"""
    return f'<div style="display:grid;grid-template-columns:repeat(2,1fr);gap:12px">{panels}</div>'


def zone_rates(zones):
    """One row per zone: on-time rate (95% interval) of C0, C1 and C2."""
    head = "".join(f'<div class="h">{t}</div>' for t in ("Zone", "Parcels / day", "C0", "C1", "C2", "C2 − C1"))
    rows = ""
    for _, r in zones.iterrows():
        cells = "".join(f'<div><b>{100 * r[c]:.0f}%</b> <small>± {100 * r[f"{c} ±95%"]:.0f}</small></div>' for c in ("C0", "C1", "C2"))
        rows += (f'<div>{ZONE_WORD[r["zone"]]}</div><div>{r["parcels_per_day"] + 1e-9:.1f}</div>{cells}'
                 f'<div>{100 * r["C2 - C1"]:+.1f} <small>[{100 * r["ci_low"]:.1f}, {100 * r["ci_high"]:.1f}] pts</small></div>')
    return f'<div class="ct-card ct-zones">{head}{rows}</div>'


def dispatcher_scores(ds):
    """One row per dispatcher: correct out of the tests, then each failure kind."""
    rows = ""
    for _, r in ds.iterrows():
        cols = [("wrong tool", r.get("wrong_tool", 0)), ("invented value", r.get("invented_or_wrong_value", 0)),
                ("assumed value", r.get("assumed_values", 0)), ("blocked by check", r.get("blocked_by_check", 0))]
        cells = "".join(f'<div><b style="color:{"var(--ink)" if v else "var(--ink3)"}">{int(v)}</b><span>{k}</span></div>' for k, v in cols)
        rows += f"""<div class="ct-score"><div class="nm">{E(str(r['dispatcher']))}</div>
<div class="big"><b>{int(r['correct'])}</b><span>/ {int(r['tests'])} correct</span></div>{cells}</div>"""
    return f'<div class="ct-scores">{rows}</div>'


# ------------------------------------------------------------------ dispatcher trace

def trace(entry):
    req, out, engine = entry["request"], entry["out"], entry["engine"]
    calls = ""
    for c in out["calls"]:
        ok = c["executed"]
        chip = '<span class="ct-chip ok">✓ checked · ran</span>' if ok else '<span class="ct-chip bad">✕ blocked by check</span>'
        args = c["args"] if isinstance(c["args"], dict) else {"raw": c["args"]}
        kv = "".join(f"<dt>{E(str(k))}</dt><dd>{E(json.dumps(v))}</dd>" for k, v in args.items()) or "<dt>args</dt><dd>none (defaults)</dd>"
        probs = "".join(f'<div style="color:#f19a9a;margin-top:6px">✕ {E(p)}</div>' for p in c["problems"])
        res = ""
        if "result" in c:
            res = "<div class='ct-sub'>Result</div><dl class='ct-kv'>" + "".join(
                f"<dt>{E(str(k))}</dt><dd>{E(v if isinstance(v, str) else json.dumps(v))}</dd>" for k, v in c["result"].items()) + "</dl>"
        calls += f"""<div class="ct-call"><div class="hd"><div class="fn">{E(c['tool'])}<span>(…)</span></div>{chip}</div>
<div class="bd"><div class="ct-sub" style="margin-top:0">Arguments</div><dl class="ct-kv">{kv}</dl>{probs}{res}</div></div>"""
    if not out["calls"]:
        calls = '<div class="ct-chip warn">no tool called</div>'
    answer = out.get("answer") or ""
    if answer.startswith("{"):
        answer = ""
    return f"""<div class="ct-msg"><div class="who">You</div><div class="you">{E(req)}</div></div>
<div class="ct-msg"><div class="who">Dispatcher<br><span style="color:var(--ink2)">{E(engine)}</span></div>
<div>{calls}{f'<div class="ct-answer">{E(answer)}</div>' if answer else ''}</div></div>"""


def disruptions(items, on=True):
    """Scripted disruptions of the instance, as chips under a label that matches the other controls."""
    kind = {"rival_swarm": "bad", "vehicle_breakdown": "warn", "rush_parcel": "warn", "depot_outage": "bad", "road_closure": "warn"}
    if not on:
        return ('<div class="ct-dis"><div class="ct-label">Scripted disruptions</div><div class="row">'
                '<span class="ct-chip">switched off · a normal day</span></div></div>')
    chips = "".join(f'<span class="ct-chip {kind.get(d["type"], "")}"><b>slot {d["slot"]}</b> {E(d["type"].replace("_", " "))}</span>'
                    for d in items)
    return f'<div class="ct-dis"><div class="ct-label">Scripted disruptions</div><div class="row">{chips}</div></div>'


def footer(stamp):
    return (f'<div class="ct-foot"><span>CS-370 Artificial Intelligence · Smart City Delivery Control Tower</span>'
            f'<span>{E(stamp)}</span></div>')
