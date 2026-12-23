"""Load our city from the CMS IDs, plus the settings our two twists need.

The OEL instance comes straight from oel_instance.make_instance, so it always
matches what the instructor generates. `overrides` lets us change any parameter
at the viva (stop location, terrain cost, twist setting, project setting) without
editing code:

    city = load_city({"terrain_cost": {"mud": 9}, "fog_radius": 3, "fleet_size": 4})

our_city() applies the OVERRIDES of settings.py; every program starts from it.
"""
from dataclasses import dataclass, field
import numpy as np

from oel_instance import make_instance, make_project_extension, reachable, TERRAINS
from members import CMS_IDS

# Grid encoding produced by oel_instance.py
BLOCKED = -1          # values 0..3 index TERRAINS = road, grass, mud, ford

# Twist defaults (our own design choices; documented in docs/partA_modelling.md)
DEFAULT_FOG_RADIUS = 2      # agent sees cells within Chebyshev distance 2 (a 5x5 window)
DEFAULT_TUNNEL_PAIRS = 2    # number of two-way teleport tunnels
DEFAULT_TUNNEL_COST = 3     # cost of one jump through a tunnel
DEFAULT_MELT_PENALTY = 1    # third twist: extra cost per move while the ice cream is undelivered


@dataclass
class City:
    instance_id: str
    grid: np.ndarray                 # (n, n) int, -1 blocked, 0..3 terrain
    terrain_cost: dict               # {"road": c, ...}
    start: tuple
    stops: list                      # list of (r, c)
    twists: list
    adversary: str
    adversary_search_depth: int
    slip_probability: float
    fog_radius: int = DEFAULT_FOG_RADIUS
    tunnel_cost: int = DEFAULT_TUNNEL_COST
    tunnels: list = field(default_factory=list)   # list of ((r1, c1), (r2, c2))
    ice_cream_stop: tuple = None     # third twist: the stop whose parcel is ice cream
    melt_penalty: int = DEFAULT_MELT_PENALTY
    project: dict = field(default_factory=dict)

    @property
    def n(self):
        return self.grid.shape[0]

    def melt_cost(self, delivered):
        """Extra cost of one move (or tunnel jump) given the stops already delivered."""
        return 0 if self.ice_cream_stop in delivered else self.melt_penalty

    def is_free(self, r, c):
        return 0 <= r < self.n and 0 <= c < self.n and self.grid[r, c] != BLOCKED

    def tunnel_exit(self, cell):
        """Other end of the tunnel at `cell`, or None."""
        for a, b in self.tunnels:
            if cell == a:
                return b
            if cell == b:
                return a
        return None


def make_tunnels(grid, instance_id, reserved, pairs=DEFAULT_TUNNEL_PAIRS):
    """Place tunnel pairs deterministically (seeded by the instance id).

    Both ends sit on free cells that are not the start or a stop, and the two
    ends are at least half the grid apart, so a tunnel is a real shortcut.
    """
    rng = np.random.default_rng(int(instance_id, 16))
    n = grid.shape[0]
    free = [tuple(map(int, p)) for p in np.argwhere(grid != BLOCKED)]
    free = [p for p in free if p not in reserved]
    tunnels, used = [], set()
    while len(tunnels) < pairs:
        a, b = (free[i] for i in rng.choice(len(free), 2, replace=False))
        far = abs(a[0] - b[0]) + abs(a[1] - b[1]) >= n // 2
        if far and a not in used and b not in used:
            tunnels.append((a, b))
            used |= {a, b}
    return tunnels


def our_city():
    """Our city with the changes written in settings.py."""
    from settings import OVERRIDES
    return load_city(OVERRIDES)


def project_settings(cms_ids, overrides):
    """The project extension with any of its settings replaced. Settings that depend on
    each other are kept consistent: a new fleet size also needs vehicle capabilities, and
    a breakdown must hit a van that exists."""
    ext = make_project_extension(cms_ids)
    changes = dict(overrides.pop("project", {}))
    changes.update({k: overrides.pop(k) for k in list(overrides) if k in ext})
    unknown = [k for k in changes if k not in ext]
    if unknown:
        raise KeyError(f"unknown project setting(s): {unknown}")
    ext.update(changes)
    for key in ("fleet_size", "vehicle_capacity", "parcels_per_day", "stress_test_parcels", "horizon_slots",
                "time_window_width_slots", "charging_bays"):
        if int(ext[key]) < 1:
            raise ValueError(f"{key} must be at least 1")
    if ext["time_window_width_slots"] > ext["horizon_slots"]:
        raise ValueError("time_window_width_slots cannot be longer than horizon_slots")
    fleet, caps = ext["fleet_size"], [list(c) for c in ext["vehicle_capabilities"]]
    if len(caps) != fleet:
        caps = [list(caps[v % len(caps)]) for v in range(fleet)]
        for cls in ext["special_parcel_classes"]:          # every class still needs a van
            if not any(cls in c for c in caps):
                caps[-1].append(cls)
    ext["vehicle_capabilities"] = caps
    ext["disruptions"] = [dict(d, target=d["target"] % fleet) if d["type"] == "vehicle_breakdown" else dict(d)
                          for d in ext["disruptions"]]
    return ext


def load_city(overrides=None, cms_ids=CMS_IDS):
    overrides = dict(overrides or {})
    project = project_settings(cms_ids, overrides)
    inst, grid = make_instance(cms_ids)
    grid = np.asarray(grid, dtype=int)

    terrain_cost = dict(inst["terrain_cost"])
    terrain_cost.update(overrides.pop("terrain_cost", {}))
    if set(terrain_cost) != set(TERRAINS) or min(terrain_cost.values()) <= 0:
        raise ValueError(f"terrain costs must be positive and use only {TERRAINS}: {terrain_cost}")
    start = tuple(overrides.pop("start", inst["start"]))
    stops = [tuple(s) for s in overrides.pop("delivery_stops", inst["delivery_stops"])]

    tunnels = overrides.pop("tunnels", None)
    if tunnels is None:
        # The tunnels belong to the generated city: they are placed around its own depot and
        # stops, so moving or adding a stop at the viva does not move the tunnels.
        generated = {tuple(inst["start"]), *map(tuple, inst["delivery_stops"])}
        tunnels = make_tunnels(grid, inst["instance_id"], generated,
                               overrides.pop("tunnel_pairs", DEFAULT_TUNNEL_PAIRS))
    tunnels = [(tuple(a), tuple(b)) for a, b in tunnels]

    city = City(
        instance_id=inst["instance_id"], grid=grid, terrain_cost=terrain_cost,
        start=start, stops=stops, twists=list(overrides.pop("twists", inst["twists"])),
        adversary=inst["adversary"], adversary_search_depth=inst["adversary_search_depth"],
        slip_probability=inst["slip_probability"], tunnels=tunnels,
        project=project,
    )
    # Ice cream goes to the stop farthest (Manhattan) from the depot by default,
    # so "deliver it first" and "do the near stops first" genuinely compete.
    city.ice_cream_stop = max(city.stops, key=lambda s: abs(s[0] - start[0]) + abs(s[1] - start[1]))

    for key, value in overrides.items():          # e.g. fog_radius, tunnel_cost, melt_penalty
        if key not in City.__dataclass_fields__ or key in ("grid", "instance_id", "project"):
            raise KeyError(f"unknown override: {key}")
        setattr(city, key, tuple(value) if key == "ice_cream_stop" else value)
    if city.ice_cream_stop not in city.stops:
        raise ValueError(f"ice_cream_stop {city.ice_cream_stop} is not a delivery stop")

    for cell in (city.start, *city.stops, *(end for pair in city.tunnels for end in pair)):
        if not city.is_free(*cell):
            raise ValueError(f"{cell} is blocked or outside the grid")
    if city.fog_radius < 1:
        raise ValueError("fog_radius must be at least 1 (the van must see the cells next to it)")
    if city.tunnel_cost <= 0 or city.melt_penalty < 0 or not 0 <= city.slip_probability < 1:
        raise ValueError("tunnel_cost must be positive, melt_penalty >= 0 and slip_probability in [0, 1)")
    if not reachable(grid.tolist(), city.start, city.stops):
        raise ValueError("some stop is unreachable from the start")
    assert list(terrain_cost) == TERRAINS
    return city
