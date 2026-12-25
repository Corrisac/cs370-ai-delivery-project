r"""Task 3: delivery risk with a Bayesian network.

World simulator (the "truth" the network never sees directly)
-------------------------------------------------------------
One run = one van crossing one cell of our city. The simulator draws:
  zone              from the cell (a random free cell, so bigger zones come up more)
  weather           clear / rain / storm
  rush_hour         yes / no
  public_event      yes / no; much likelier in the centre       (extra cause 1 from our instance)
  vehicle_condition good / worn                                 (extra cause 2 from our instance)
  congestion        low / medium / high, from a traffic score =
                    zone base + rush + weather + event + noise
  delay             yes if the travel time is over 1.6x normal; the travel time
                    grows with congestion, bad weather and a worn vehicle, plus noise

The Bayesian network has the same 7 variables and 8 directed edges:

    Roots (no incoming edges): zone, weather, rush_hour, vehicle_condition
    Edges:
      zone              -> public_event
      zone              -> congestion
      rush_hour         -> congestion
      weather           -> congestion
      public_event      -> congestion
      congestion        -> delay
      weather           -> delay          (direct path, even on an empty road)
      vehicle_condition -> delay          (forms v-structure with congestion)

Its graph is our model of what causes what; its tables are learned from
simulator runs by counting.

Inference: exact with pgmpy's variable elimination; approximate with our own
rejection sampling. Planning: risk-aware cost c * (1 + lambda * P(delay | zone, evidence)).
"""
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=FutureWarning)
from pgmpy.factors.discrete import TabularCPD          # noqa: E402
from pgmpy.inference import VariableElimination        # noqa: E402
from pgmpy.models import DiscreteBayesianNetwork       # noqa: E402

from delivery.costmap import cost_map_vectorised      # noqa: E402

STATES = {
    "zone": ["centre", "north", "south", "east_west"],
    "weather": ["clear", "rain", "storm"],
    "rush_hour": ["no", "yes"],
    "public_event": ["no", "yes"],
    "vehicle_condition": ["good", "worn"],
    "congestion": ["low", "medium", "high"],
    "delay": ["no", "yes"],
}
PARENTS = {
    "zone": [],
    "weather": [],
    "rush_hour": [],
    "vehicle_condition": [],
    "public_event": ["zone"],
    "congestion": ["zone", "rush_hour", "weather", "public_event"],
    "delay": ["congestion", "weather", "vehicle_condition"],
}
ORDER = ["zone", "weather", "rush_hour", "vehicle_condition", "public_event", "congestion", "delay"]
N_RUNS = 10_000             # simulator runs used for counting (brief: at least 2,000)
LAPLACE = 1.0               # add-one smoothing so rare parent combinations get no 0/1 probabilities


# ------------------------------------------------------------------ zones of our city

def zone_of(cell, n):
    """centre: the middle block; north / south: top and bottom bands; east_west: the rest."""
    r, c = cell
    lo, hi = n // 4, n - 1 - n // 4
    if lo <= r <= hi and lo <= c <= hi:
        return "centre"
    if r < lo:
        return "north"
    if r > hi:
        return "south"
    return "east_west"


def zone_grid(city):
    return np.array([[zone_of((r, c), city.n) for c in range(city.n)] for r in range(city.n)])


# ------------------------------------------------------------------ the simulator

# hidden parameters of the world (the network does not get these)
P_WEATHER = [0.60, 0.30, 0.10]
P_RUSH = 0.30
P_WORN = 0.20
P_EVENT = {"centre": 0.25, "north": 0.05, "south": 0.10, "east_west": 0.05}
ZONE_TRAFFIC = {"centre": 0.8, "north": 0.0, "south": 0.3, "east_west": 0.2}
LATE = 1.6                  # late = travel time over 1.6x normal (gives ~25% late trips overall)


def world_travel(rng, zone, weather, rush, event, worn):
    """The world's hidden travel mechanism, shared by this simulator and the
    Task 4 daily simulation. Inputs are arrays (zone names, weather index 0-2,
    booleans). Returns (congestion index 0-2, travel time as a multiple of normal)."""
    n = len(zone)
    traffic = (np.vectorize(ZONE_TRAFFIC.get)(zone) + 1.0 * rush + np.array([0, 0.5, 1.0])[weather]
               + 1.4 * event + rng.normal(0, 0.5, n))
    congestion = np.digitize(traffic, [1.2, 2.4])                       # 0 low, 1 medium, 2 high
    travel = (1.0 + np.array([0.0, 0.25, 0.6])[congestion] + np.array([0.0, 0.1, 0.35])[weather]
              + 0.3 * worn + rng.lognormal(-2.0, 0.6, n))
    return congestion, travel


def simulate(city, n_runs=N_RUNS, seed=0):
    """n_runs independent cell crossings. Returns a DataFrame of state names."""
    rng = np.random.default_rng(seed)
    cm = cost_map_vectorised(city.grid, city.terrain_cost)
    cells = np.argwhere(np.isfinite(cm))
    picks = cells[rng.integers(len(cells), size=n_runs)]
    zone = np.array([zone_of(tuple(p), city.n) for p in picks])
    weather = rng.choice(3, size=n_runs, p=P_WEATHER)
    rush = rng.random(n_runs) < P_RUSH
    worn = rng.random(n_runs) < P_WORN
    event = rng.random(n_runs) < np.vectorize(P_EVENT.get)(zone)
    congestion, travel = world_travel(rng, zone, weather, rush, event, worn)
    delay = travel > LATE
    return pd.DataFrame({
        "zone": zone,
        "weather": np.array(STATES["weather"])[weather],
        "rush_hour": np.where(rush, "yes", "no"),
        "public_event": np.where(event, "yes", "no"),
        "vehicle_condition": np.where(worn, "worn", "good"),
        "congestion": np.array(STATES["congestion"])[congestion],
        "delay": np.where(delay, "yes", "no"),
    })


# ------------------------------------------------------------------ learning by counting

def count_cpts(data, alpha=LAPLACE):
    """P(node | parents) = (count(node, parents) + alpha) / (count(parents) + alpha * |node|).
    Returns {node: array of shape (|node|, prod |parents|)} in pgmpy's column order
    (first parent varies slowest)."""
    cpts = {}
    for node in ORDER:
        parents = PARENTS[node]
        k = len(STATES[node])
        node_idx = data[node].map({s: i for i, s in enumerate(STATES[node])}).to_numpy()
        col = np.zeros(len(data), dtype=int)
        n_cols = 1
        for p in parents:                                   # mixed-radix column index
            size = len(STATES[p])
            col = col * size + data[p].map({s: i for i, s in enumerate(STATES[p])}).to_numpy()
            n_cols *= size
        counts = np.zeros((k, n_cols))
        np.add.at(counts, (node_idx, col), 1)
        cpts[node] = (counts + alpha) / (counts.sum(axis=0, keepdims=True) + alpha * k)
    return cpts


def build_network(cpts):
    model = DiscreteBayesianNetwork([(p, n) for n in ORDER for p in PARENTS[n]])
    for node in ORDER:
        model.add_cpds(TabularCPD(
            node, len(STATES[node]), cpts[node],
            evidence=PARENTS[node] or None,
            evidence_card=[len(STATES[p]) for p in PARENTS[node]] or None,
            state_names={v: STATES[v] for v in [node] + PARENTS[node]}))
    assert model.check_model()
    return model


class RiskModel:
    """Learned network + exact inference, plus the risk-aware cost map for planning."""

    def __init__(self, city, n_runs=N_RUNS, seed=0):
        self.city = city
        self.data = simulate(city, n_runs, seed)
        self.cpts = count_cpts(self.data)
        self.model = build_network(self.cpts)
        self.ve = VariableElimination(self.model)
        self.lam = city.project["risk_lambda"]
        self.zones = zone_grid(city)

    def query(self, var, evidence=None):
        """Exact P(var | evidence) as {state: probability}."""
        f = self.ve.query([var], evidence=evidence or {}, show_progress=False)
        return dict(zip(f.state_names[var], (float(x) for x in f.values), strict=True))

    def p_delay(self, zone, evidence=None):
        ev = dict(evidence or {})
        ev["zone"] = zone
        return self.query("delay", ev)["yes"]

    def zone_risk(self, evidence=None):
        """P(delay = yes | zone, evidence) for each zone (evidence about zone itself is ignored)."""
        ev = {k: v for k, v in (evidence or {}).items() if k != "zone"}
        return {z: self.p_delay(z, ev) for z in STATES["zone"]}

    def risk_cost_map(self, evidence=None, zone_evidence=None):
        """Terrain cost x (1 + lambda * P(delay | the cell's zone, evidence)).
        zone_evidence: extra evidence for single zones, e.g. {"centre": {"public_event": "yes"}}."""
        base = cost_map_vectorised(self.city.grid, self.city.terrain_cost)
        mult = np.ones_like(base)
        risk = {}
        for z in STATES["zone"]:
            ev = {k: v for k, v in (evidence or {}).items() if k != "zone"}
            ev.update((zone_evidence or {}).get(z, {}))
            risk[z] = self.p_delay(z, ev)
            mult[self.zones == z] = 1 + self.lam * risk[z]
        return base * mult, risk


# ------------------------------------------------------------------ our rejection sampling

def ancestral_sample(cpts, n, rng):
    """n joint samples from the network, parents before children. Returns {node: int array}."""
    out = {}
    for node in ORDER:
        col = np.zeros(n, dtype=int)
        for p in PARENTS[node]:
            col = col * len(STATES[p]) + out[p]
        probs = cpts[node][:, col]                          # (|node|, n): one column per sample
        u = rng.random(n)
        out[node] = (u[None, :] > np.cumsum(probs, axis=0)).sum(axis=0)   # inverse-CDF draw
    return out


def rejection_sampling(cpts, var, evidence, n, seed=0, batch=200_000):
    """Estimate P(var | evidence) from n *generated* samples: keep those that
    agree with the evidence, and count var among them. Returns (estimate dict,
    accepted samples, seconds)."""
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    counts = np.zeros(len(STATES[var]))
    done, accepted = 0, 0
    while done < n:
        m = min(batch, n - done)
        s = ancestral_sample(cpts, m, rng)
        keep = np.ones(m, dtype=bool)
        for k, v in evidence.items():
            keep &= s[k] == STATES[k].index(v)
        counts += np.bincount(s[var][keep], minlength=len(STATES[var]))
        accepted += int(keep.sum())
        done += m
    est = counts / counts.sum() if accepted else np.full(len(STATES[var]), np.nan)
    return dict(zip(STATES[var], est, strict=True)), accepted, time.perf_counter() - t0


# ------------------------------------------------------------------ the questions

QUERIES = [
    ("Q1", "delay", {"weather": "rain", "rush_hour": "yes"},
     "Delay on a rainy rush-hour trip?"),
    ("Q2", "delay", {"zone": "centre", "public_event": "yes"},
     "Delay in the centre during a public event?"),
    ("Q3", "public_event", {"zone": "centre", "congestion": "high", "rush_hour": "no"},
     "Diagnosis: centre is jammed outside rush hour; is there an event?"),
    ("Q4a", "vehicle_condition", {"delay": "yes"},
     "Explaining away (1): a delivery was late; is the van worn?"),
    ("Q4b", "vehicle_condition", {"delay": "yes", "congestion": "high"},
     "Explaining away (2): late, and the road was jammed; is the van worn?"),
    ("Q5", "delay", {"weather": "storm", "vehicle_condition": "worn", "zone": "centre", "rush_hour": "yes"},
     "Worst case: worn van, centre, storm, rush hour"),
]
TARGET_STATE = {"delay": "yes", "public_event": "yes", "vehicle_condition": "worn"}
