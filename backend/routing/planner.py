"""Turns raw routes + forecasts into scored, ranked route options."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from . import geo, weather
from .risk import Risk, assess

MAX_DRAW_POINTS = 1200
ROUTE_NAMES = ["Route A", "Route B", "Route C", "Route D"]


@dataclass
class Checkpoint:
    mile: float
    lat: float
    lon: float
    eta: datetime
    conditions: dict | None
    assessment: dict | None

    def as_dict(self, departure: datetime) -> dict:
        return {
            "mile": round(self.mile, 1),
            "lat": round(self.lat, 5),
            "lon": round(self.lon, 5),
            "eta": self.eta.isoformat(),
            "hours_from_departure": round((self.eta - departure).total_seconds() / 3600, 2),
            "conditions": self.conditions,
            "risk": self.assessment,
        }


def build_checkpoints(raw, departure: datetime, interval_mi: float) -> list[tuple[float, float, float, datetime]]:
    """(mile, lat, lon, eta) every `interval_mi` miles plus the destination.

    The ETA at each checkpoint comes from the route's own per-step timing,
    so the forecast is read for the hour the truck is actually there.
    """
    cum = geo.cumulative_miles(raw.points)
    # ORS distance is authoritative; scale our haversine miles to match it.
    scale = raw.distance_mi / cum[-1] if cum[-1] else 1.0
    cum = [c * scale for c in cum]
    out = []
    for mile in geo.checkpoint_miles(cum[-1], interval_mi):
        lat, lon = geo.point_at_mile(raw.points, cum, mile)
        secs = geo.interpolate(cum, raw.seconds_at_vertex, mile)
        out.append((mile, lat, lon, departure + timedelta(seconds=secs)))
    return out


def risk_miles(checkpoints: list[Checkpoint], total_mi: float) -> tuple[dict, float, float]:
    """Miles per risk level, distance-weighted average risk, unforecast miles.

    Each mile of road takes the risk of its nearest checkpoint: a checkpoint
    covers half the gap back to the previous one and half the gap forward to
    the next.
    """
    miles = {level.name: 0.0 for level in Risk}
    weighted = 0.0
    covered = 0.0
    unknown = 0.0
    for i, cp in enumerate(checkpoints):
        lo = 0.0 if i == 0 else (checkpoints[i - 1].mile + cp.mile) / 2
        hi = total_mi if i == len(checkpoints) - 1 else (cp.mile + checkpoints[i + 1].mile) / 2
        span = max(0.0, hi - lo)
        if cp.assessment is None:
            unknown += span
            continue
        miles[cp.assessment["level"]] += span
        weighted += cp.assessment["score"] * span
        covered += span
    avg = weighted / covered if covered else 0.0
    return {k: round(v, 1) for k, v in miles.items()}, round(avg, 3), round(unknown, 1)


def rank_key(route: dict) -> tuple:
    """The brief's order: fewest Severe miles, fewest High miles, lowest
    average risk, shortest time. No-Travel miles are worse than Severe, so any
    route with them sorts below every route without them."""
    m = route["risk_miles"]
    return (
        round(m["NO_TRAVEL"], 1),
        round(m["SEVERE"], 1),
        round(m["HIGH"], 1),
        round(route["avg_risk"], 2),
        route["duration_s"],
    )


def explain(best: dict, others: list[dict]) -> str:
    m = best["risk_miles"]
    parts = [f"{best['name']} is recommended"]
    if m["NO_TRAVEL"] > 0:
        return (f"Every route crosses No-Travel conditions. {best['name']} has the least "
                f"({m['NO_TRAVEL']:.0f} mi). Consider delaying departure and use the forecast slider to find a safer window.")
    if not others:
        return f"{best['name']} is the only route available."
    reasons = []
    for other in others:
        om = other["risk_miles"]
        if om["NO_TRAVEL"] > m["NO_TRAVEL"]:
            reasons.append(f"{other['name']} crosses {om['NO_TRAVEL']:.0f} mi of No-Travel conditions")
        elif om["SEVERE"] > m["SEVERE"]:
            reasons.append(f"{other['name']} has {om['SEVERE'] - m['SEVERE']:.0f} more Severe miles")
        elif om["HIGH"] > m["HIGH"]:
            reasons.append(f"{other['name']} has {om['HIGH'] - m['HIGH']:.0f} more High-risk miles")
        elif round(other["avg_risk"], 2) > round(best["avg_risk"], 2):
            reasons.append(f"{other['name']} has a higher average risk ({other['avg_risk']:.2f} vs {best['avg_risk']:.2f})")
        else:
            diff = (other["duration_s"] - best["duration_s"]) / 60
            reasons.append(f"{other['name']} is equally safe but {diff:.0f} min slower")
    return parts[0] + ": " + "; ".join(reasons) + "."


def plan(raw_routes, departure: datetime, load_lb: float, interval_mi: float) -> dict:
    per_route = [build_checkpoints(r, departure, interval_mi) for r in raw_routes]
    all_locs = [(lat, lon) for cps in per_route for (_, lat, lon, _) in cps]
    series = weather.fetch_series(all_locs)

    routes = []
    for idx, (raw, cps) in enumerate(zip(raw_routes, per_route)):
        checkpoints = []
        for mile, lat, lon, eta in cps:
            cond = weather.sample(weather.lookup(series, lat, lon), eta)
            assessment = None
            if cond is not None:
                assessment = assess(cond["wind_mph"], cond["rain_in_hr"], cond["snow_in_hr"], load_lb).as_dict()
            checkpoints.append(Checkpoint(mile, lat, lon, eta, cond, assessment))

        miles, avg, unknown = risk_miles(checkpoints, raw.distance_mi)
        worst = max((c.assessment["score"] for c in checkpoints if c.assessment), default=0)
        routes.append({
            "id": idx,
            "name": ROUTE_NAMES[idx],
            "distance_mi": round(raw.distance_mi, 1),
            "duration_s": round(raw.duration_s),
            "departure": departure.isoformat(),
            "arrival": (departure + timedelta(seconds=raw.duration_s)).isoformat(),
            "geometry": [[round(p[0], 5), round(p[1], 5)] for p in geo.downsample(raw.points, MAX_DRAW_POINTS)],
            "checkpoints": [c.as_dict(departure) for c in checkpoints],
            "risk_miles": miles,
            "unforecast_miles": unknown,
            "avg_risk": avg,
            "worst_risk": Risk(worst).name,
        })

    ordered = sorted(routes, key=rank_key)
    for rank, r in enumerate(ordered, start=1):
        r["rank"] = rank
        r["recommended"] = rank == 1
    best = ordered[0]
    return {
        "routes": routes,
        "recommended_id": best["id"],
        "explanation": explain(best, ordered[1:]),
    }
