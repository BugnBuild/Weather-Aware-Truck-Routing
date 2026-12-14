"""Weather grid along the trip corridor for the 0-48 h forecast slider.

We lay a regular lat/lon grid over the routes' bounding box, keep only grid
points within the corridor (a band around any route), and return every hour
from departure to departure + 48 h in one response. The browser then scrubs
through hours locally, so moving the slider never waits on the network.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta

from . import geo, weather
from .risk import assess

HOURS = 48
MAX_POINTS = 180


def _corridor_points(routes: list[list[tuple[float, float]]], corridor_mi: float, step_deg: float):
    lats = [p[0] for r in routes for p in r]
    lons = [p[1] for r in routes for p in r]
    pad_lat = corridor_mi / 69.0
    mid = math.radians((min(lats) + max(lats)) / 2)
    pad_lon = corridor_mi / (69.0 * max(math.cos(mid), 0.2))
    lat0, lat1 = min(lats) - pad_lat, max(lats) + pad_lat
    lon0, lon1 = min(lons) - pad_lon, max(lons) + pad_lon

    # Route vertices spaced roughly a quarter of the corridor width apart.
    anchors = []
    for r in routes:
        cum = geo.cumulative_miles(r)
        spacing = max(corridor_mi / 4, 1.0)
        m = 0.0
        while m <= cum[-1]:
            anchors.append(geo.point_at_mile(r, cum, m))
            m += spacing
        anchors.append(r[-1])

    lon_step = step_deg / max(math.cos(mid), 0.2)
    n_lat = int((lat1 - lat0) / step_deg) + 1
    n_lon = int((lon1 - lon0) / lon_step) + 1
    grid_lat = [lat0 + i * step_deg for i in range(n_lat)]
    grid_lon = [lon0 + j * lon_step for j in range(n_lon)]
    inside = [[any(geo.haversine_mi((la, lo), a) <= corridor_mi for a in anchors) for lo in grid_lon]
              for la in grid_lat]
    inside = _close_holes(inside)
    return [(round(grid_lat[i], 3), round(grid_lon[j], 3))
            for i in range(n_lat) for j in range(n_lon) if inside[i][j]]


def _close_holes(mask: list[list[bool]]) -> list[list[bool]]:
    """Morphological closing (dilate then erode, 3x3). Fills the thin gaps
    that appear between two routes that run a little more than a corridor
    apart, without growing the outer edge of the corridor."""
    rows, cols = len(mask), len(mask[0]) if mask else 0

    def neighbours(m, i, j):
        return [m[a][b] for a in range(max(0, i - 1), min(rows, i + 2))
                for b in range(max(0, j - 1), min(cols, j + 2))]

    dilated = [[any(neighbours(mask, i, j)) for j in range(cols)] for i in range(rows)]
    return [[all(neighbours(dilated, i, j)) or mask[i][j] for j in range(cols)] for i in range(rows)]


def corridor_grid(routes: list[list[tuple[float, float]]]) -> tuple[list[tuple[float, float]], float]:
    """Grid points inside the corridor, coarsening until under MAX_POINTS."""
    length = max(geo.cumulative_miles(r)[-1] for r in routes)
    corridor_mi = max(15.0, min(60.0, length * 0.08))
    step = max(0.1, corridor_mi / 69.0 / 1.5)
    for _ in range(12):
        pts = _corridor_points(routes, corridor_mi, step)
        if len(pts) <= MAX_POINTS:
            return pts, step
        step *= 1.25
    return pts[:MAX_POINTS], step


def build(routes: list[list[tuple[float, float]]], departure: datetime, load_lb: float) -> dict:
    points, step = corridor_grid(routes)
    series = weather.fetch_series(points)
    start = departure.replace(minute=0, second=0, microsecond=0)
    hours = [start + timedelta(hours=h) for h in range(HOURS + 1)]

    risk, wind, rain, snow = [], [], [], []
    for t in hours:
        r_row, w_row, ra_row, s_row = [], [], [], []
        for lat, lon in points:
            c = weather.sample(weather.lookup(series, lat, lon), t)
            if c is None:
                r_row.append(None); w_row.append(None); ra_row.append(None); s_row.append(None)
                continue
            r_row.append(int(assess(c["wind_mph"], c["rain_in_hr"], c["snow_in_hr"], load_lb).level))
            w_row.append(c["wind_mph"])
            ra_row.append(c["rain_in_hr"])
            s_row.append(c["snow_in_hr"])
        risk.append(r_row); wind.append(w_row); rain.append(ra_row); snow.append(s_row)

    return {
        "points": [[p[0], p[1]] for p in points],
        "cell_deg": round(step, 4),
        "hours": [t.isoformat() for t in hours],
        "layers": {"risk": risk, "wind_mph": wind, "rain_in_hr": rain, "snow_in_hr": snow},
    }
