"""OpenRouteService client: geocoding and heavy-goods-vehicle directions.

We ask ORS for up to 3 alternative routes. ORS only returns alternatives for
shorter trips (and sometimes fewer than requested), so when it comes back
with fewer than 3 distinct routes we force extra ones through a waypoint
pushed to the left / right of the straight line between origin and
destination. That way the driver always gets 3 real choices.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache

from . import geo

log = logging.getLogger(__name__)

PROFILE = "driving-hgv"
LATLON_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


class RoutingError(Exception):
    """Problem the user can act on (bad address, no route, missing key)."""


@dataclass
class Place:
    label: str
    lat: float
    lon: float

    def as_dict(self) -> dict:
        return {"label": self.label, "lat": self.lat, "lon": self.lon}


@dataclass
class RawRoute:
    points: list[tuple[float, float]]  # (lat, lon)
    seconds_at_vertex: list[float]  # elapsed driving time at each vertex
    distance_mi: float
    duration_s: float
    via: tuple[float, float] | None = None


def _headers() -> dict:
    if not settings.ORS_API_KEY:
        raise RoutingError("ORS_API_KEY is not set on the server.")
    return {"Authorization": settings.ORS_API_KEY, "Content-Type": "application/json"}


def _cached(key_parts: object, fn):
    key = "ors:" + hashlib.sha1(json.dumps(key_parts, sort_keys=True).encode()).hexdigest()
    hit = cache.get(key)
    if hit is not None:
        return hit
    value = fn()
    cache.set(key, value, 60 * 60 * 6)
    return value


def geocode(text: str) -> Place:
    match = LATLON_RE.match(text or "")
    if match:
        lat, lon = float(match.group(1)), float(match.group(2))
        return Place(f"{lat:.4f}, {lon:.4f}", lat, lon)
    if not text or not text.strip():
        raise RoutingError("Origin and destination are required.")

    def fetch():
        resp = requests.get(
            f"{settings.ORS_GEOCODE_BASE_URL}/search",
            params={"text": text, "size": 1},
            headers=_headers(),
            timeout=settings.HTTP_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        return resp.json()

    try:
        data = _cached(["geocode", text.strip().lower()], fetch)
    except requests.RequestException as exc:
        log.warning("Geocoding failed: %s", exc)
        raise RoutingError(f"Could not look up '{text}'. Try again in a moment.") from exc

    features = data.get("features") or []
    if not features:
        raise RoutingError(f"Could not find a place called '{text}'.")
    lon, lat = features[0]["geometry"]["coordinates"]
    return Place(features[0]["properties"].get("label", text), lat, lon)


def autocomplete(text: str) -> list[dict]:
    if not text or len(text.strip()) < 3:
        return []

    def fetch():
        resp = requests.get(
            f"{settings.ORS_GEOCODE_BASE_URL}/autocomplete",
            params={"text": text, "size": 5},
            headers=_headers(),
            timeout=settings.HTTP_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        return resp.json()

    try:
        data = _cached(["autocomplete", text.strip().lower()], fetch)
    except requests.RequestException:
        return []
    out = []
    for f in data.get("features", []):
        lon, lat = f["geometry"]["coordinates"]
        out.append({"label": f["properties"].get("label", ""), "lat": lat, "lon": lon})
    return out


def _directions(coords_lonlat: list[list[float]], alternatives: int, snap_radius: float = 350.0) -> list[dict]:
    base_body: dict = {
        "coordinates": coords_lonlat,
        "instructions": True,
        "units": "m",
        "preference": "recommended",
        "options": {"vehicle_type": "hgv"},
        "radiuses": [snap_radius] * len(coords_lonlat),
    }

    def _do_request(body: dict) -> dict:
        resp = requests.post(
            f"{settings.ORS_DIRECTIONS_BASE_URL}/v2/directions/{PROFILE}/geojson",
            json=body,
            headers=_headers(),
            timeout=settings.HTTP_TIMEOUT_SECONDS,
        )
        if resp.status_code >= 400:
            try:
                message = resp.json().get("error", {}).get("message", resp.text)
            except ValueError:
                message = resp.text
            # Turn the raw ORS distance-limit message into plain English.
            if "6000000" in message or "greater than 6000" in message:
                raise RoutingError(
                    "This trip is too long for the routing service (over 6,000 km / 3,700 mi). "
                    "Try a shorter route within one continent."
                )
            raise RoutingError(f"Routing service: {message}")
        return resp.json()

    # Try with alternatives first; fall back to a single route if the trip is
    # too long for ORS's alternative-routes algorithm (> 100 km limit).
    if alternatives > 1:
        body_with_alt = {**base_body, "alternative_routes": {"target_count": alternatives, "weight_factor": 1.6, "share_factor": 0.6}}
        try:
            data = _cached(["dir", body_with_alt], lambda: _do_request(body_with_alt))
            return data.get("features", [])
        except RoutingError as exc:
            if "exceed" not in str(exc).lower() and "limit" not in str(exc).lower() and "approximated" not in str(exc).lower():
                raise
            log.info("Alternative routes rejected (trip too long); falling back to single route: %s", exc)

    try:
        data = _cached(["dir", base_body], lambda: _do_request(base_body))
    except requests.RequestException as exc:
        raise RoutingError("Routing service is unreachable. Try again in a moment.") from exc
    return data.get("features", [])


def parse_feature(feature: dict) -> RawRoute:
    """Turn an ORS GeoJSON feature into points plus elapsed time per vertex.

    ORS gives a duration per instruction step (with the vertex range it
    covers), so we spread each step's time over its vertices in proportion to
    distance. That keeps checkpoint ETAs honest: slow city streets get more
    time than open interstate of the same length.
    """
    coords = feature["geometry"]["coordinates"]
    points = [(c[1], c[0]) for c in coords]
    cum = geo.cumulative_miles(points)
    summary = feature["properties"].get("summary", {})
    total_s = float(summary.get("duration", 0.0))
    total_mi = float(summary.get("distance", 0.0)) / geo.METERS_PER_MILE or cum[-1]

    seconds = [0.0] * len(points)
    steps = [s for seg in feature["properties"].get("segments", []) for s in seg.get("steps", [])]
    filled = False
    if steps:
        filled = True
        for step in steps:
            start, end = step.get("way_points", [0, 0])
            if end >= len(points) or start > end:
                filled = False
                break
            span = cum[end] - cum[start]
            base = seconds[start]
            dur = float(step.get("duration", 0.0))
            for i in range(start + 1, end + 1):
                frac = (cum[i] - cum[start]) / span if span > 0 else 1.0
                seconds[i] = base + dur * frac
    if not filled or (seconds[-1] <= 0 and total_s > 0):
        # Fallback: constant average speed along the line.
        seconds = [total_s * (c / cum[-1]) if cum[-1] else 0.0 for c in cum]
    elif total_s > 0 and seconds[-1] > 0:
        # Rescale so the last vertex matches the official route duration.
        k = total_s / seconds[-1]
        seconds = [s * k for s in seconds]

    return RawRoute(points, seconds, total_mi, total_s or seconds[-1])


def _is_duplicate(candidate: RawRoute, existing: list[RawRoute]) -> bool:
    for r in existing:
        if abs(candidate.distance_mi - r.distance_mi) / max(r.distance_mi, 1) < 0.01 and \
                abs(candidate.duration_s - r.duration_s) / max(r.duration_s, 1) < 0.01:
            return True
    return False


def get_routes(origin: Place, destination: Place, want: int = 3) -> list[RawRoute]:
    o = [origin.lon, origin.lat]
    d = [destination.lon, destination.lat]
    features = _directions([o, d], want)
    if not features:
        raise RoutingError("No truck route found between these places.")

    routes: list[RawRoute] = []
    for f in features:
        r = parse_feature(f)
        if not _is_duplicate(r, routes):
            routes.append(r)

    if len(routes) >= want:
        return routes[:want]

    # Top up with forced detours when ORS returned fewer than `want` routes.
    # For long trips (> 100 km), ORS rejects the alternative_routes algorithm
    # and also rejects via-points further than 350 m from a road. The safest
    # via-points are actual vertices from the base route geometry — they are on
    # the road by construction. Use the 1/3 and 2/3 distance marks of the base
    # route, with no snap needed because the coordinates are exact road points.
    a, b = (origin.lat, origin.lon), (destination.lat, destination.lon)
    straight_km = geo.haversine_mi(a, b) * 1.60934

    if routes and straight_km > 100:
        base_points = routes[0].points
        cum = geo.cumulative_miles(base_points)
        total_mi = cum[-1]
        # Pick via-points at 33 %, 50 % and 66 % of route distance.
        # Send coordinates with enough decimal precision that ORS snaps exactly.
        for frac in (0.33, 0.50, 0.66, 0.25, 0.75):
            if len(routes) >= want:
                break
            via_lat, via_lon = geo.point_at_mile(base_points, cum, frac * total_mi)
            # Round to 5 dp (~1 m precision) — exact enough to hit the road.
            via = [round(via_lon, 5), round(via_lat, 5)]
            try:
                # Use a 500 m snap radius so a rounding nudge doesn't reject it.
                extra = _directions([o, via, d], 1, snap_radius=500.0)
            except RoutingError as exc:
                log.info("Route-point detour at %.1f%% skipped: %s", frac * 100, exc)
                continue
            if extra:
                r = parse_feature(extra[0])
                r.via = (via_lat, via_lon)
                if not _is_duplicate(r, routes):
                    routes.append(r)
    else:
        for fraction in (0.12, -0.12, 0.25, -0.25):
            if len(routes) >= want:
                break
            via = geo.offset_point(a, b, fraction)
            try:
                extra = _directions([o, [via[1], via[0]], d], 1)
            except RoutingError as exc:
                log.info("Detour via %s skipped: %s", via, exc)
                continue
            if extra:
                r = parse_feature(extra[0])
                r.via = via
                if not _is_duplicate(r, routes):
                    routes.append(r)

    return routes[:want]
