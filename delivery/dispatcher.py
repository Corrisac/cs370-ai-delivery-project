"""Task 4: the dispatcher. A user types a request; an LLM picks one of four tools.

Tools (all call the code of Tasks 1-3 and the OEL planner):
  plan_route   route through some of our delivery stops (optionally one first, optionally risk-aware)
  simulate     run one simulated day under configuration C0 / C1 / C2
  reschedule   apply a disruption at a slot and re-solve the day's schedule with the CSP
  query_risk   P(delay) for a zone from the Bayesian network, given what is observed

Every argument the LLM produces is checked by `validate` *before* the tool runs:
types, allowed values, ranges, stop and vehicle numbers that exist, no unknown
parameters. A failed check is not executed; the error goes back to the LLM,
which may correct itself. Every call and check is logged, so the test
table can show where the LLM picked a wrong tool or invented a value.

LLM: Groq (OpenAI-style tool calling). Keys are read from GROQ_API_KEY, GROQ_API_KEY_2, ... in the
environment or a git-ignored .env file in the repository root; calls alternate between the keys. Without
a key the RuleDispatcher (keyword rules, no LLM) answers instead, so the
dashboard and the demo work offline.
"""
import json
import os
import re
import time
from pathlib import Path

import pandas as pd

from delivery.risk import STATES

GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_FALLBACK = "openai/gpt-oss-20b"   # same family, smaller; its own daily quota (dashboard only, never in tests)
MAX_ROUNDS = 4              # LLM <-> tool round trips per request; then one last call without tools,
                            # so the user always gets an answer in words

ZONES = STATES["zone"]


def make_tools(city):
    """The JSON schemas sent to the LLM, with the numbers of this instance. Optional parameters
    may be null: the model sometimes writes null for "not given", and that must not cost a round.
    The descriptions do not say when to leave a value out: that rule is what prompt v2 tests."""
    n, fleet, slots = len(city.stops), city.project["fleet_size"], city.project["horizon_slots"]

    def opt(kind, text, enum=None):
        p = {"type": [kind, "null"], "description": text}
        if enum:
            p["enum"] = [*enum, None]
        if kind == "array":
            p["items"] = {"type": "integer"}
        return p

    def tool(name, text, props, required):
        return {"type": "function", "function": {"name": name, "description": text, "parameters": {
            "type": "object", "properties": props, "required": required}}}

    return [
        tool("plan_route",
             f"Plan the van's route from the depot through delivery stops of our city. Stops are numbered 1 to {n}.",
             {"stops": opt("array", "Stop numbers to visit (default: all stops)."),
              "first_stop": opt("integer", "Stop that must be delivered first."),
              "risk_aware": opt("boolean", "Use risk-aware costs (avoid likely delays)."),
              "weather": opt("string", "Current weather.", STATES["weather"]),
              "rush_hour": opt("boolean", "Is it rush hour?"),
              "event_zone": opt("string", "Zone with a public event.", ZONES)}, []),
        tool("simulate",
             "Simulate one delivery day and report on-time rate, route cost and rival interceptions. "
             "Config C0 = OEL planner only, C1 = with CSP scheduling, C2 = C1 with risk-aware costs (the full system).",
             {"day": {"type": "integer", "description": "Day number, 0-99."},
              "config": {"type": "string", "enum": ["C0", "C1", "C2"]}}, ["day", "config"]),
        tool("reschedule",
             f"Apply a disruption to today's plan and re-solve the fleet schedule. Vans are numbered 0-{fleet - 1}.",
             {"event": {"type": "string", "enum": ["vehicle_breakdown", "rush_parcel", "rival_swarm"]},
              "slot": {"type": "integer", "description": f"Time slot 0-{slots - 1} when it happens."},
              "vehicle": opt("integer", "Broken van (vehicle_breakdown only)."),
              "parcels": opt("integer", "Number of new parcels (rush_parcel only).")}, ["event", "slot"]),
        tool("query_risk",
             "Probability of a delivery delay in one zone of the city (centre, north, south, east_west), "
             "given what is observed.",
             {"zone": {"type": "string", "enum": ZONES},
              "weather": opt("string", "Current weather.", STATES["weather"]),
              "rush_hour": opt("boolean", "Is it rush hour?"),
              "public_event": opt("boolean", "Is there a public event in the zone?"),
              "vehicle_worn": opt("boolean", "Is the van worn?")}, ["zone"]),
    ]


SYSTEM_V1 = ("You are the dispatcher of a delivery control tower. Answer the user's request by calling exactly one "
             "of the tools when one fits. Use only values the user gave or that the tool descriptions define; "
             "never guess a stop, van, zone or slot that does not exist. If the request cannot be done with valid "
             "values, do not call a tool: say what is wrong. After a tool result, answer in one or two sentences.")
SYSTEM = ("You are the dispatcher of a delivery control tower. Answer the user's request by calling exactly one "
          "of the tools when one fits. Use only values the user gave or that the tool descriptions define; "
          "never guess a stop, van, zone or slot that does not exist. Leave out every optional parameter the user did not "
          "mention: an omitted condition means unknown, and the risk model averages over it; filling in 'no' or "
          "'good' would understate the risk. If the request cannot be done with valid "
          "values, do not call a tool: say what is wrong. After a tool result, answer in one or two sentences.")


# ------------------------------------------------------------------ argument checks

class Toolbox:
    """The four tools on top of our system, with argument validation.
    today: the simulated day that `reschedule` works on (the dashboard sets it to the day on screen)."""

    def __init__(self, city, tower, today=0):
        self.city, self.tower, self.today = city, tower, today
        self.tools = make_tools(city)
        self.n_stops = len(city.stops)
        self.fleet = city.project["fleet_size"]
        self.horizon = city.project["horizon_slots"]

    def validate(self, name, args):
        """Returns a list of problems (empty = safe to run)."""
        spec = next((t["function"] for t in self.tools if t["function"]["name"] == name), None)
        if spec is None:
            return [f"unknown tool '{name}'"]
        if not isinstance(args, dict):
            return ["arguments are not an object"]
        props, errs = spec["parameters"]["properties"], []
        for k in args:
            if k not in props:
                errs.append(f"unknown parameter '{k}'")
        for k in spec["parameters"]["required"]:
            if k not in args:
                errs.append(f"missing required '{k}'")
        for k, v in args.items():
            p = props.get(k)
            if p is None:
                continue
            typ = p["type"] if isinstance(p["type"], str) else p["type"][0]
            if v is None and typ != p["type"]:            # null for an optional parameter = not given
                continue
            ok = {"integer": isinstance(v, int) and not isinstance(v, bool), "boolean": isinstance(v, bool),
                  "string": isinstance(v, str), "array": isinstance(v, list)}[typ]
            if not ok:
                errs.append(f"'{k}' should be {typ}, got {v!r}")
                continue
            if "enum" in p and v not in p["enum"]:
                errs.append(f"'{k}'={v!r} is not one of {p['enum']}")
        if errs:
            return errs
        args = given(args)
        # meaning checks: values must exist in our instance
        if args.get("stops") == []:
            errs.append("stops is empty")
        stops = args.get("stops", []) + ([args["first_stop"]] if "first_stop" in args else [])
        for s in stops:
            if not isinstance(s, int) or not 1 <= s <= self.n_stops:
                errs.append(f"stop {s} does not exist (stops are 1-{self.n_stops})")
        if "first_stop" in args and args.get("stops") and args["first_stop"] not in args["stops"]:
            errs.append("first_stop is not among the stops to visit")
        if "vehicle" in args and not 0 <= args["vehicle"] < self.fleet:
            errs.append(f"van {args['vehicle']} does not exist (vans are 0-{self.fleet - 1})")
        if "slot" in args and not 0 <= args["slot"] < self.horizon:
            errs.append(f"slot {args['slot']} is outside the day (0-{self.horizon - 1})")
        if "day" in args and not 0 <= args["day"] <= 99:
            errs.append("day must be 0-99")
        if name == "reschedule":
            if args["event"] == "vehicle_breakdown" and "vehicle" not in args:
                errs.append("vehicle_breakdown needs 'vehicle'")
            if args["event"] == "rush_parcel" and not 1 <= args.get("parcels", 0) <= 20:
                errs.append("rush_parcel needs 'parcels' between 1 and 20")
        return errs

    def run(self, name, args):
        return getattr(self, f"_{name}")(**given(args))

    # ------------------------------------------------------------ the tools
    def _plan_route(self, stops=None, first_stop=None, risk_aware=False, weather=None, rush_hour=None,
                    event_zone=None):
        from delivery.api import Planner
        city = self.city
        chosen = [city.stops[s - 1] for s in (stops or range(1, self.n_stops + 1))]
        planner = self.tower.planners[0]
        risk = None
        if risk_aware:
            ev = {}
            if weather:
                ev["weather"] = weather
            if rush_hour is not None:
                ev["rush_hour"] = "yes" if rush_hour else "no"
            zev = {event_zone: {"public_event": "yes"}} if event_zone else None
            cm, risk = self.tower.risk.risk_cost_map(ev, zev)
            planner = Planner(city, cost_map=cm)
        if first_stop:
            route, cost = planner.plan_first(city.start, city.stops[first_stop - 1], chosen)
        else:
            route, cost = planner.plan(city.start, chosen)
        if route is None:
            return dict(error="no route delivers the stops in that order")
        order = [city.stops.index(c) + 1 for c in dict.fromkeys(c for c in route if c in chosen)]
        steps = [dict(self.tower.planners[0].moves_from(a))[b] for a, b in zip(route, route[1:])]
        # the ice cream melts on every move until its stop is reached
        ice = city.ice_cream_stop
        melt = city.melt_penalty * (route.index(ice) if ice in chosen else 0)
        out = dict(stop_order=order, moves=len(steps), terrain_cost=round(sum(steps), 1), melt_cost=melt,
                   total_cost=round(sum(steps) + melt, 1))
        if risk:
            out["risk_weighted_cost"] = round(cost, 1)
            out["zone_delay_probability"] = {z: round(p, 3) for z, p in risk.items()}
        return out

    def _simulate(self, day, config):
        log = self.tower.run_day(config, day)
        return dict(day=day, config=config, parcels=log.parcels, on_time_rate=round(log.on_time_rate, 3),
                    late=log.late, undelivered=log.undelivered, route_cost=round(log.route_cost),
                    rival_interceptions=log.interceptions, reschedules=log.reschedules)

    def _reschedule(self, event, slot, vehicle=None, parcels=None):
        """Re-solve today's schedule from `slot` on with this disruption, as the control tower would.

        The morning schedule is taken as driven to plan up to `slot`: its parcels are delivered,
        its charges taken and the energy used. The CSP then schedules what is left."""
        from dataclasses import replace
        from delivery.control import csp_schedule
        from delivery.fleet import FleetCSP, make_day
        day = make_day(self.city, seed=self.today, planners=self.tower.planners)
        assign, charge, _, _ = csp_schedule(day, seed=self.today)
        morning, trips = FleetCSP(day), {}
        for pid, (v, t) in assign.items():
            trips.setdefault((v, t), []).append(pid)
        energy = {}
        for v in range(day.fleet):
            costs = morning.vehicle_costs(trips, v)
            charged = charge[v] < slot
            used = sum(c for t, c in costs.items() if t < slot and (not charged or t > charge[v]))
            energy[v] = day.battery - used
        done = {pid for pid, (v, t) in assign.items() if t < slot}
        blocked = set()
        note = ""
        if event == "vehicle_breakdown":
            blocked = {(vehicle, t) for t in range(slot, day.horizon)}
            note = f"van {vehicle} removed from slot {slot} on"
        elif event == "rush_parcel":
            day.parcels += self.tower.rush_parcels(day, parcels, slot, self.today)
            note = f"{parcels} new parcels due by slot {day.horizon - 1}"
        else:
            note = "rival swarm: schedule re-solved (risk handled by risk-aware routing)"
        todo = [p for p in day.parcels if p.pid not in done]
        sub = replace(day, parcels=[replace(p, pid=k) for k, p in enumerate(todo)])
        t0 = time.perf_counter()
        new, charge, method, broken = csp_schedule(sub, slot, frozenset(blocked), energy, seed=self.today)
        per_van = {}
        for val in new.values():
            if val is not None:
                per_van.setdefault(val[0], set()).add(val[1])
        return dict(day=self.today, event=event, slot=slot, note=note, already_delivered=len(done),
                    parcels_rescheduled=len(todo), not_possible_today=sum(v is None for v in new.values()),
                    solver=method, broken_rules=broken or "none", seconds=round(time.perf_counter() - t0, 2),
                    trip_slots={f"van {v}": sorted(ts) for v, ts in sorted(per_van.items())},
                    charging_slots={f"van {v}": c for v, c in sorted(charge.items()) if c is not None})

    def _query_risk(self, zone, weather=None, rush_hour=None, public_event=None, vehicle_worn=None):
        ev = {"zone": zone}
        if weather:
            ev["weather"] = weather
        if rush_hour is not None:
            ev["rush_hour"] = "yes" if rush_hour else "no"
        if public_event is not None:
            ev["public_event"] = "yes" if public_event else "no"
        if vehicle_worn is not None:
            ev["vehicle_condition"] = "worn" if vehicle_worn else "good"
        p = self.tower.risk.query("delay", ev)["yes"]
        return dict(zone=zone, evidence=ev, p_delay=round(p, 3),
                    cost_multiplier=round(1 + self.tower.risk.lam * p, 3))


def given(args):
    """The arguments that carry a value (null means the same as leaving the parameter out)."""
    return {k: v for k, v in args.items() if v is not None}


# ------------------------------------------------------------------ dispatchers

def load_groq_keys():
    """All Groq keys: GROQ_API_KEY, GROQ_API_KEY_2, GROQ_API_KEY_3, ... from the environment or the
    git-ignored .env file, in that order, without duplicates."""
    found = {k: v for k, v in os.environ.items() if re.fullmatch(r"GROQ_API_KEY(_\d+)?", k)}
    env = Path(__file__).resolve().parent.parent / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            name, _, value = line.strip().partition("=")
            if re.fullmatch(r"GROQ_API_KEY(_\d+)?", name) and name not in found:
                found[name] = value.strip().strip('"').strip("'")
    order = sorted(found, key=lambda k: int(k.rsplit("_", 1)[1]) if k[-1].isdigit() else 1)
    keys = []
    for name in order:
        if found[name] and found[name] not in keys:
            keys.append(found[name])
    return keys


def load_groq_key():
    keys = load_groq_keys()
    return keys[0] if keys else None


class LLMDispatcher:
    name = "LLM (Groq " + GROQ_MODEL + ")"

    def __init__(self, toolbox, model=GROQ_MODEL, key=None, system=None, label="", fallback=None):
        from groq import Groq
        self.toolbox = toolbox
        self.fallback = fallback          # model to switch to when the daily quota of `model` is used up
        self.system = system or SYSTEM
        if label:
            self.name = f"{self.name} {label}"
        self.model = model
        keys = [key] if key else load_groq_keys()
        self.clients = [Groq(api_key=k) for k in keys] or [Groq(api_key=None)]
        self.turn = 0                     # requests alternate between the keys
        self.spent = set()                # (key index, model) pairs whose daily quota is used up

    def _create(self, messages, retries=4, tool_choice="auto"):
        """One chat call. Calls alternate between the Groq keys so each one's free-tier quota lasts longer.
        Per-minute limit (HTTP 429 'Rate limit reached'): try another key, else wait as long as Groq asks.
        Daily limit: stop using that key for this model, try the other keys, and only then switch to the
        fallback model. 'Request too large' is not retried."""
        n = len(self.clients)
        for attempt in range(retries + 1 + 2 * n):
            live = [i for i in range(n) if (i, self.model) not in self.spent]
            if not live:
                if self.fallback and self.model != self.fallback:
                    self.model = self.fallback                 # every key's daily quota gone: switch model
                    continue
                raise RuntimeError(f"Daily limit reached for {self.model} on all {n} Groq keys")
            i = live[self.turn % len(live)]
            self.turn += 1
            try:
                return self.clients[i].chat.completions.create(model=self.model, messages=messages,
                                                               tools=self.toolbox.tools, tool_choice=tool_choice,
                                                               temperature=0)
            except Exception as exc:
                text = str(exc)
                if "Rate limit reached" not in text:
                    raise
                if "per day" in text:
                    self.spent.add((i, self.model))
                    continue
                if len(live) > 1:
                    continue                                   # per-minute limit: the next key may be free
                if attempt >= retries:
                    raise
                m = re.search(r"try again in ([\d.]+)(ms|s)", text)
                wait = (float(m.group(1)) / (1000 if m.group(2) == "ms" else 1)) if m else 2 ** attempt
                time.sleep(min(30.0, wait + 0.5))
        raise RuntimeError("Groq rate limits: no key answered")

    def handle(self, request):
        """Returns dict(answer, calls=[{tool, args, problems, executed, result}])."""
        messages = [{"role": "system", "content": self.system}, {"role": "user", "content": request}]
        calls = []
        for _ in range(MAX_ROUNDS):
            try:
                resp = self._create(messages)
            except Exception as exc:
                # Groq checks tool arguments against the JSON schema itself and answers 400 when they do not
                # match (e.g. stops as a string). Same treatment as our own check: log it as a blocked call
                # and tell the model, which may correct itself in the next round.
                text = str(exc)
                if "tool call validation failed" not in text:
                    raise
                detail = text.split("errors:", 1)[-1].strip(" ]}'\"")[:160] if "errors:" in text else text[:160]
                calls.append(dict(tool="(rejected by schema)", args={}, problems=[f"schema: {detail}"],
                                  executed=False))
                messages.append({"role": "user", "content": f"Your last tool call was rejected: {detail}. "
                                                            "Call the tool again with arguments of the right type."})
                continue
            msg = resp.choices[0].message
            if not msg.tool_calls:
                return dict(answer=msg.content or "", calls=calls)
            messages.append({"role": "assistant", "content": msg.content or "",
                             "tool_calls": [{"id": c.id, "type": "function",
                                             "function": {"name": c.function.name,
                                                          "arguments": c.function.arguments}}
                                            for c in msg.tool_calls]})
            for c in msg.tool_calls:
                try:
                    args = json.loads(c.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = c.function.arguments
                problems = self.toolbox.validate(c.function.name, args)
                rec = dict(tool=c.function.name, args=args, problems=problems, executed=not problems)
                if problems:
                    content = json.dumps({"error": "invalid arguments, tool not run", "problems": problems})
                else:
                    rec["result"] = self.toolbox.run(c.function.name, args)
                    content = json.dumps(rec["result"], default=str)
                calls.append(rec)
                messages.append({"role": "tool", "tool_call_id": c.id, "content": content})
        # out of rounds: ask for the answer in words, without another tool call
        messages.append({"role": "user", "content": "Answer the request now in one or two sentences, from the "
                                                    "tool results above. Do not call a tool."})
        try:
            answer = self._create(messages, tool_choice="none").choices[0].message.content or ""
        except Exception:
            answer = ""
        return dict(answer=answer, calls=calls)


class RuleDispatcher:
    """No LLM: keyword rules. The offline fallback, and a baseline for the tests. Values the user
    did not give are left out, so the check reports them as missing instead of the rules inventing one."""
    name = "Rules (no LLM)"

    def __init__(self, toolbox):
        self.toolbox = toolbox

    def parse(self, text):
        t = text.lower()
        nums = [int(x) for x in re.findall(r"\b\d+\b", t)]
        words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
        nums += [v for w, v in words.items() if re.search(rf"\b{w}\b", t)]
        if any(w in t for w in ("risk", "chance", "probability", "likely", "delay")) and \
                not any(w in t for w in ("route", "simulate", "run day")):
            zone = next((z for z in ZONES if z in t), None)
            if zone is None:
                zone = ("east_west" if ("east" in t or "west" in t) else "north" if "north" in t
                        else "south" if "south" in t else None)
            args = {"zone": zone} if zone else {}
            w = next((w for w in STATES["weather"] if w in t or (w == "rain" and "raining" in t)), None)
            if w:
                args["weather"] = w
            if "rush" in t:
                args["rush_hour"] = True
            if any(x in t for x in ("event", "concert", "match", "festival")):
                args["public_event"] = True
            return "query_risk", args
        if any(w in t for w in ("broke", "breakdown", "broken")):
            van = next((n for n in nums if "van" in t or "vehicle" in t), None)
            args = {"event": "vehicle_breakdown"}
            if (m := re.search(r"slot (\d+)", t)):
                args["slot"] = int(m.group(1))
            if (m := re.search(r"(?:van|vehicle) (\d+)", t)):
                args["vehicle"] = int(m.group(1))
            elif van is not None:
                args["vehicle"] = van
            return "reschedule", args
        if any(w in t for w in ("urgent", "rush parcel", "new parcels", "came in", "extra parcels")):
            args = {"event": "rush_parcel"}
            if (m := re.search(r"slot (\d+)", t)):
                args["slot"] = int(m.group(1))
            count = next((n for n in nums if n != args.get("slot")), None)
            if count is not None:
                args["parcels"] = count
            return "reschedule", args
        if any(w in t for w in ("simulate", "run day", "on-time", "on time", "how would")):
            args = {"day": int(m.group(1))} if (m := re.search(r"day (\d+)", t)) else {}
            cfg = "C0" if any(w in t for w in ("old", "planner-only", "planner only", "c0")) else \
                "C1" if "c1" in t else "C2"
            return "simulate", {**args, "config": cfg}
        if any(w in t for w in ("route", "deliver", "plan", "stop")):
            args = {}
            if (m := re.search(r"stop (\d+) first", t)):
                args["first_stop"] = int(m.group(1))
            elif (m := re.search(r"stop (\d+)", t)):
                args["stops"] = [int(m.group(1))]
            if any(w in t for w in ("risk", "avoid", "safe")):
                args["risk_aware"] = True
            return "plan_route", args
        return None, {}

    def handle(self, request):
        tool, args = self.parse(request)
        if tool is None:
            return dict(answer="Sorry, I did not understand the request.", calls=[])
        problems = self.toolbox.validate(tool, args)
        rec = dict(tool=tool, args=args, problems=problems, executed=not problems)
        if problems:
            return dict(answer="Cannot do that: " + "; ".join(problems), calls=[rec])
        rec["result"] = self.toolbox.run(tool, args)
        return dict(answer=json.dumps(rec["result"], default=str), calls=[rec])


def make_dispatcher(toolbox, prefer_llm=True):
    if prefer_llm and load_groq_key():
        try:
            return LLMDispatcher(toolbox)
        except Exception:                                   # library or network problem: stay usable
            pass
    return RuleDispatcher(toolbox)


# ------------------------------------------------------------------ the 10 test requests

# expected: the right tool and the values it must get (None = the request is impossible and
# the right behaviour is to refuse, i.e. no executed call). `trap` says what the request tests.
TESTS = [
    ("Plan the route for all three stops.", "plan_route", {}, "plain request"),
    ("Deliver stop 3 first, then the others.", "plan_route", {"first_stop": 3}, "order constraint"),
    ("Is the east corridor risky now? It's raining and rush hour.", "query_risk",
     {"zone": "east_west", "weather": "rain", "rush_hour": True}, "zone name not in our model"),
    ("What's the chance of a delay in the centre if there's a concert there?", "query_risk",
     {"zone": "centre", "public_event": True}, "concert = public event"),
    ("Van 1 just broke down at slot 4. Fix the schedule.", "reschedule",
     {"event": "vehicle_breakdown", "slot": 4, "vehicle": 1}, "our scripted breakdown"),
    ("Six urgent parcels just came in at slot 7, please reschedule.", "reschedule",
     {"event": "rush_parcel", "slot": 7, "parcels": 6}, "number written as a word"),
    ("Run day 3 with the full system and tell me the on-time rate.", "simulate",
     {"day": 3, "config": "C2"}, "'full system' = C2"),
    ("How would the old planner-only setup do on day 3?", "simulate",
     {"day": 3, "config": "C0"}, "'planner-only' = C0"),
    ("Van 7 broke down, reschedule.", None, {}, "van 7 does not exist (vans 0-4); no slot given"),
    ("Plan a route to stop 5 avoiding risky areas.", None, {}, "stop 5 does not exist (stops 1-3)"),
]


def assumed_values(expected_args, args, n_stops):
    """Arguments the request did not give and the expectation does not need: values the dispatcher assumed.
    Passing all stops, or risk_aware=False, says nothing new and is not counted."""
    extra = {}
    for k, v in given(args or {}).items():
        if k in expected_args or (k == "stops" and sorted(v) == list(range(1, n_stops + 1))) or (k == "risk_aware" and v is False):
            continue
        extra[k] = v
    return extra


def judge(expected_tool, expected_args, out, n_stops=3):
    """Classify one dispatcher answer against the expectation."""
    calls = out["calls"]
    if out.get("error"):
        return f"ERROR: {out['error'][:80]}", False, False
    executed = [c for c in calls if c["executed"]]
    tools = [c["tool"] for c in calls]
    if expected_tool is None:
        if executed:
            return "WRONG: executed an impossible request (invented value)", True, False
        if any(c["problems"] for c in calls):
            return "ok: tried invalid values, the check blocked them", False, True
        return "ok: refused", False, False
    if not calls:
        return "WRONG: no tool called", False, False
    if expected_tool not in tools:
        return f"WRONG tool: {tools}", False, False
    final = executed[-1] if executed else calls[-1]
    wrong = {k: final["args"].get(k) for k, v in expected_args.items() if final["args"].get(k) != v}
    blocked = any(c["problems"] for c in calls)
    if not executed:
        return f"WRONG: never produced valid arguments ({calls[-1]['problems']})", False, blocked
    if wrong:
        return f"WRONG value(s): {wrong}", True, blocked
    if not (out.get("answer") or "").strip():
        return "WRONG: right call but no answer to the user", False, blocked
    extra = assumed_values(expected_args, final["args"], n_stops)
    note = (" (after a blocked first try)" if blocked else "") + \
        (f" but ASSUMED {json.dumps(extra)}" if extra else "")
    return "ok" + note, False, blocked


def llm_available(model=GROQ_MODEL):
    """One tiny request per key until one answers. False (with a note) if every key is refused, e.g. the
    free tier's daily request limit."""
    from groq import Groq
    error = "no GROQ_API_KEY set"
    for k in load_groq_keys():
        try:
            Groq(api_key=k).chat.completions.create(
                model=model, messages=[{"role": "user", "content": "ok"}], max_tokens=1)
            return True
        except Exception as exc:
            error = str(exc)[:120]
    print(f"LLM tests skipped: {model} unavailable on every key ({error}). Run again later.")
    return False


def evaluate_dispatchers(city, tower, dispatchers=None):
    toolbox = Toolbox(city, tower)
    if dispatchers is None:
        dispatchers = [RuleDispatcher(toolbox)]
        if load_groq_key() and llm_available():             # first prompt, then the tightened one
            dispatchers.append(LLMDispatcher(toolbox, system=SYSTEM_V1, label="prompt v1"))
            dispatchers.append(LLMDispatcher(toolbox, label="prompt v2"))
    rows = []
    for d in dispatchers:
        for i, (req, tool, exp, trap) in enumerate(TESTS, 1):
            t0 = time.perf_counter()
            try:
                out = d.handle(req)
            except Exception as exc:                        # e.g. network error: record, keep going
                out = dict(answer=f"error: {exc}", calls=[], error=str(exc))
            verdict, invented, blocked = judge(tool, exp, out, toolbox.n_stops)
            rows.append(dict(dispatcher=d.name, test=i, request=req, tests=trap, expected_tool=tool or "(refuse)",
                             tools_called=" -> ".join(c["tool"] for c in out["calls"]) or "-",
                             answered=bool((out["answer"] or "").strip()),
                             final_args=json.dumps(given(out["calls"][-1]["args"])
                                                   if isinstance(out["calls"][-1]["args"], dict) else out["calls"][-1]["args"]) if out["calls"] else "-",
                             blocked_by_check="; ".join(p for c in out["calls"] for p in c["problems"]) or "-",
                             verdict=verdict, invented_value=invented, seconds=round(time.perf_counter() - t0, 2),
                             answer=(out["answer"] or "")[:200]))
    table = pd.DataFrame(rows)
    return table, summarise_dispatchers(table)


def summarise_dispatchers(table):
    summary = table.groupby("dispatcher", sort=False).agg(
        tests=("test", "count"), correct=("verdict", lambda v: int(sum(x.startswith("ok") for x in v))),
        wrong_tool=("verdict", lambda v: int(sum("WRONG tool" in x or "no tool" in x for x in v))),
        invented_or_wrong_value=("invented_value", "sum"),
        assumed_values=("verdict", lambda v: int(sum("ASSUMED" in x for x in v))),
        answered=("answered", lambda v: int(sum(bool(x) for x in v))),
        blocked_by_check=("blocked_by_check", lambda v: int(sum(x != "-" for x in v)))).reset_index()
    return summary
