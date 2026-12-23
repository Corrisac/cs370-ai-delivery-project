"""The one place to change a parameter at the viva.

Everything reads OVERRIDES: run_all.py (OEL and project), the dashboard, and
plan() / cost() in delivery/api.py. Leave it empty for the generated instance.

Examples (combine as many as you like):

    OVERRIDES = {"terrain_cost": {"mud": 9}}
    OVERRIDES = {"delivery_stops": [[15, 1], [21, 17], [0, 2]]}
    OVERRIDES = {"fog_radius": 6, "melt_penalty": 3, "tunnel_cost": 5}
    OVERRIDES = {"slip_probability": 0.4, "adversary_search_depth": 3}
    OVERRIDES = {"fleet_size": 4, "vehicle_capacity": 5, "risk_lambda": 2.0}
    OVERRIDES = {"disruptions": [{"slot": 3, "type": "depot_outage", "target": 2}]}

An unknown name or an impossible value stops with a message that says what is wrong.
"""

OVERRIDES = {}
