"""Open-Meteo hourly forecasts (free, no API key).

Units are requested in metric (the API's defaults) and converted here so the
risk rules always see mph and in/hr, whatever Open-Meteo's unit flags do.
Locations are rounded to ~1 km and fetched in batches, and each location's
full hourly series is cached, so re-running a plan (or changing the sampling
interval) is nearly free.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

KMH_TO_MPH = 0.621371
MM_TO_IN = 1 / 25.4
CM_TO_IN = 1 / 2.54
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
BATCH = 50
FORECAST_DAYS = 16  # Open-Meteo's maximum


class WeatherError(Exception):
    pass


def _key(lat: float, lon: float) -> tuple[float, float]:
    return (round(lat, 2), round(lon, 2))


def _cache_key(k: tuple[float, float]) -> str:
    return f"wx:{k[0]:.2f}:{k[1]:.2f}"


def _parse_series(block: dict) -> dict:
    h = block["hourly"]
    def col(name):
        return [v if v is not None else 0.0 for v in h.get(name, [0.0] * len(h["time"]))]

    start = datetime.fromisoformat(h["time"][0]).replace(tzinfo=timezone.utc)
    wind = col("wind_speed_10m")
    gust = col("wind_gusts_10m")
    rain = col("rain")
    showers = col("showers")
    snow = col("snowfall")
    return {
        "start": start.isoformat(),
        "wind_mph": [round(v * KMH_TO_MPH, 1) for v in wind],
        "gust_mph": [round(v * KMH_TO_MPH, 1) for v in gust],
        "rain_in_hr": [round((r + s) * MM_TO_IN, 3) for r, s in zip(rain, showers)],
        "snow_in_hr": [round(v * CM_TO_IN, 3) for v in snow],
    }


def fetch_series(locations: list[tuple[float, float]]) -> dict[tuple[float, float], dict]:
    """Hourly series (UTC) for each (lat, lon), keyed by the rounded location."""
    keys = list(dict.fromkeys(_key(*loc) for loc in locations))
    out: dict[tuple[float, float], dict] = {}
    missing = []
    for k in keys:
        hit = cache.get(_cache_key(k))
        if hit is not None:
            out[k] = hit
        else:
            missing.append(k)

    for i in range(0, len(missing), BATCH):
        chunk = missing[i:i + BATCH]
        params = {
            "latitude": ",".join(f"{k[0]:.2f}" for k in chunk),
            "longitude": ",".join(f"{k[1]:.2f}" for k in chunk),
            "hourly": HOURLY_VARS,
            "timezone": "GMT",
            "forecast_days": FORECAST_DAYS,
        }
        try:
            resp = requests.get(settings.OPEN_METEO_URL, params=params, timeout=settings.HTTP_TIMEOUT_SECONDS)
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            log.warning("Open-Meteo request failed: %s", exc)
            raise WeatherError("Weather service is unreachable. Try again in a moment.") from exc
        blocks = data if isinstance(data, list) else [data]
        for k, block in zip(chunk, blocks):
            series = _parse_series(block)
            cache.set(_cache_key(k), series, 60 * 30)
            out[k] = series
    return out


def sample(series: dict, when: datetime) -> dict | None:
    """Conditions for the hour nearest `when`, or None if outside the forecast."""
    start = datetime.fromisoformat(series["start"])
    idx = round((when - start).total_seconds() / 3600)
    if idx < 0 or idx >= len(series["wind_mph"]):
        return None
    return {
        "time": (start + timedelta(hours=idx)).isoformat(),
        "wind_mph": series["wind_mph"][idx],
        "gust_mph": series["gust_mph"][idx],
        "rain_in_hr": series["rain_in_hr"][idx],
        "snow_in_hr": series["snow_in_hr"][idx],
    }


def lookup(series_by_key: dict, lat: float, lon: float) -> dict:
    return series_by_key[_key(lat, lon)]


def forecast_end() -> datetime:
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    return now + timedelta(days=FORECAST_DAYS) - timedelta(hours=1)
