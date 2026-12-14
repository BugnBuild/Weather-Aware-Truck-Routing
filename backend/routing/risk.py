"""Weather risk rules from the assessment brief.

Everything here is pure and side-effect free so it can be unit tested in
isolation from the routing and weather APIs.

Boundary convention: the brief's bands share their edges (e.g. rain
0.10-0.25 and 0.25-0.50). We treat every lower bound as inclusive and every
upper bound as exclusive, so a value sitting on an edge falls into the *more*
cautious band. The two "No Travel" rows written with ">" (rain > 1.00,
snow > 3.0) are kept strictly greater-than, exactly as written.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


# (minimum value, level) pairs, checked from most to least severe.
WIND_MPH_BANDS = [(55, Risk.NO_TRAVEL), (45, Risk.SEVERE), (35, Risk.HIGH), (25, Risk.MODERATE)]
RAIN_IN_HR_BANDS = [(0.50, Risk.SEVERE), (0.25, Risk.HIGH), (0.10, Risk.MODERATE)]
SNOW_IN_HR_BANDS = [(2.0, Risk.SEVERE), (1.0, Risk.HIGH), (0.5, Risk.MODERATE)]
RAIN_NO_TRAVEL_ABOVE = 1.00
SNOW_NO_TRAVEL_ABOVE = 3.0

# Load rules
HEAVY_LOAD_NO_TRAVEL_LB = 30_000  # 45-54 mph + load > 30,000 lb -> No Travel
HEAVY_LOAD_SEVERE_LB = 40_000  # 35-44 mph + load > 40,000 lb -> Severe


def _band(value: float, bands: list[tuple[float, Risk]]) -> Risk:
    for minimum, level in bands:
        if value >= minimum:
            return level
    return Risk.LOW


def classify_wind(wind_mph: float) -> Risk:
    return _band(wind_mph, WIND_MPH_BANDS)


def classify_rain(rain_in_hr: float) -> Risk:
    if rain_in_hr > RAIN_NO_TRAVEL_ABOVE:
        return Risk.NO_TRAVEL
    return _band(rain_in_hr, RAIN_IN_HR_BANDS)


def classify_snow(snow_in_hr: float) -> Risk:
    if snow_in_hr > SNOW_NO_TRAVEL_ABOVE:
        return Risk.NO_TRAVEL
    return _band(snow_in_hr, SNOW_IN_HR_BANDS)


def apply_load_rules(wind_mph: float, load_lb: float) -> Risk:
    """Risk added purely by the combination of wind and load weight."""
    if wind_mph >= 55:
        return Risk.NO_TRAVEL
    if 45 <= wind_mph < 55 and load_lb > HEAVY_LOAD_NO_TRAVEL_LB:
        return Risk.NO_TRAVEL
    if 35 <= wind_mph < 45 and load_lb > HEAVY_LOAD_SEVERE_LB:
        return Risk.SEVERE
    return Risk.LOW


@dataclass
class Assessment:
    level: Risk
    wind: Risk
    rain: Risk
    snow: Risk
    load: Risk
    drivers: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "level": self.level.name,
            "score": int(self.level),
            "by_factor": {
                "wind": self.wind.name,
                "rain": self.rain.name,
                "snow": self.snow.name,
                "load": self.load.name,
            },
            "drivers": self.drivers,
        }


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Assessment:
    """Overall checkpoint risk = the worst of every individual rule."""
    wind = classify_wind(wind_mph)
    rain = classify_rain(rain_in_hr)
    snow = classify_snow(snow_in_hr)
    load = apply_load_rules(wind_mph, load_lb)
    level = max(wind, rain, snow, load)

    drivers: list[str] = []
    if level > Risk.LOW:
        if wind == level:
            drivers.append(f"Wind {wind_mph:.0f} mph")
        if rain == level:
            drivers.append(f"Rain {rain_in_hr:.2f} in/hr")
        if snow == level:
            drivers.append(f"Snow {snow_in_hr:.2f} in/hr")
        if load == level and load > wind:
            drivers.append(f"Wind {wind_mph:.0f} mph with {load_lb:,.0f} lb load")
    return Assessment(level, wind, rain, snow, load, drivers)
