"""Small geometry helpers. Coordinates are (lat, lon) tuples in degrees."""
from __future__ import annotations

import bisect
import math

EARTH_RADIUS_MI = 3958.7613
METERS_PER_MILE = 1609.344


def haversine_mi(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def cumulative_miles(points: list[tuple[float, float]]) -> list[float]:
    out = [0.0]
    for prev, cur in zip(points, points[1:]):
        out.append(out[-1] + haversine_mi(prev, cur))
    return out


def interpolate(values_at: list[float], values: list[float], x: float) -> float:
    """Linear interpolation of `values` (defined at sorted `values_at`) at x."""
    if x <= values_at[0]:
        return values[0]
    if x >= values_at[-1]:
        return values[-1]
    i = bisect.bisect_right(values_at, x)
    x0, x1 = values_at[i - 1], values_at[i]
    if x1 == x0:
        return values[i]
    t = (x - x0) / (x1 - x0)
    return values[i - 1] + t * (values[i] - values[i - 1])


def point_at_mile(points: list[tuple[float, float]], cum: list[float], mile: float) -> tuple[float, float]:
    lat = interpolate(cum, [p[0] for p in points], mile)
    lon = interpolate(cum, [p[1] for p in points], mile)
    return (lat, lon)


def checkpoint_miles(total_miles: float, interval_mi: float) -> list[float]:
    """0, interval, 2*interval, ... and always the destination."""
    miles = [0.0]
    m = interval_mi
    while m < total_miles - 0.5:  # skip a sliver checkpoint right before arrival
        miles.append(m)
        m += interval_mi
    if total_miles > 0:
        miles.append(total_miles)
    return miles


def downsample(points: list, max_points: int) -> list:
    """Keep first/last and evenly spaced vertices; good enough for drawing."""
    if len(points) <= max_points:
        return points
    step = (len(points) - 1) / (max_points - 1)
    return [points[round(i * step)] for i in range(max_points)]


def offset_point(a: tuple[float, float], b: tuple[float, float], fraction: float) -> tuple[float, float]:
    """Point beside the midpoint of a->b, pushed sideways by `fraction` of the
    a->b distance (positive = left of travel direction). Used to force
    genuinely different alternative routes via a waypoint."""
    mid_lat = (a[0] + b[0]) / 2
    mid_lon = (a[1] + b[1]) / 2
    scale = math.cos(math.radians(mid_lat)) or 1e-6
    # work in a locally flat x/y (degrees of lon scaled to match lat)
    dx = (b[1] - a[1]) * scale
    dy = b[0] - a[0]
    # left-perpendicular of (dx, dy) is (-dy, dx)
    return (mid_lat + dx * fraction, mid_lon + (-dy * fraction) / scale)
