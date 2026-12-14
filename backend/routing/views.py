import json
import logging
from datetime import datetime, timedelta, timezone

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import geo, heatmap, ors, planner, weather

log = logging.getLogger(__name__)

ALLOWED_INTERVALS = (10, 25, 50)
MAX_LOAD_LB = 120_000


class BadRequest(Exception):
    pass


def _error(message: str, status: int = 400) -> JsonResponse:
    return JsonResponse({"error": message}, status=status)


def _json_body(request) -> dict:
    try:
        return json.loads(request.body or b"{}")
    except ValueError as exc:
        raise BadRequest("Request body must be JSON.") from exc


def _parse_departure(value) -> datetime:
    if not value:
        raise BadRequest("Departure date/time is required.")
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise BadRequest("Departure must be an ISO date-time, e.g. 2026-12-15T08:00:00+05:30.") from exc
    if dt.tzinfo is None:
        raise BadRequest("Departure must include a time-zone offset.")
    dt = dt.astimezone(timezone.utc)
    now = datetime.now(timezone.utc)
    if dt < now - timedelta(hours=1):
        raise BadRequest("Departure is in the past. Pick a time from now onward.")
    if dt > weather.forecast_end() - timedelta(days=2):
        raise BadRequest("Departure is too far ahead: forecasts cover about the next 14 days.")
    return dt


def _parse_load(value) -> float:
    try:
        load = float(value)
    except (TypeError, ValueError) as exc:
        raise BadRequest("Load weight must be a number of pounds.") from exc
    if load < 0 or load > MAX_LOAD_LB:
        raise BadRequest(f"Load weight must be between 0 and {MAX_LOAD_LB:,} lb.")
    return load


@require_GET
def health(request):
    return JsonResponse({"ok": True})


@require_GET
def autocomplete(request):
    try:
        return JsonResponse({"results": ors.autocomplete(request.GET.get("q", ""))})
    except ors.RoutingError as exc:
        return _error(str(exc), 503)


@csrf_exempt
@require_POST
def plan(request):
    try:
        body = _json_body(request)
        departure = _parse_departure(body.get("departure"))
        load_lb = _parse_load(body.get("load_lb"))
        interval = int(body.get("interval_mi", 25))
        if interval not in ALLOWED_INTERVALS:
            raise BadRequest("Checkpoint interval must be 10, 25 or 50 miles.")

        origin = ors.geocode(body.get("origin", ""))
        destination = ors.geocode(body.get("destination", ""))
        straight_mi = geo.haversine_mi((origin.lat, origin.lon), (destination.lat, destination.lon))
        if straight_mi < 1:
            raise BadRequest("Origin and destination are the same place.")
        if straight_mi > 3_700:
            raise BadRequest(
                f"Origin and destination are {round(straight_mi):,} miles apart. "
                "The routing service only supports trips within one continent (under ~3,700 mi / 6,000 km). "
                "Please choose an origin and destination in the same country or region."
            )

        raw_routes = ors.get_routes(origin, destination, want=3)
        last_arrival = departure + timedelta(seconds=max(r.duration_s for r in raw_routes))
        if last_arrival > weather.forecast_end():
            raise BadRequest("This trip ends beyond the forecast window. Pick an earlier departure.")

        result = planner.plan(raw_routes, departure, load_lb, interval)
        result.update({
            "origin": origin.as_dict(),
            "destination": destination.as_dict(),
            "load_lb": load_lb,
            "interval_mi": interval,
            "departure": departure.isoformat(),
        })
        return JsonResponse(result)
    except BadRequest as exc:
        return _error(str(exc))
    except ors.RoutingError as exc:
        return _error(str(exc), 422)
    except weather.WeatherError as exc:
        return _error(str(exc), 503)
    except Exception:  # pragma: no cover - last-resort guard
        log.exception("plan failed")
        return _error("Something went wrong while planning. Please try again.", 500)


@csrf_exempt
@require_POST
def heatmap_view(request):
    try:
        body = _json_body(request)
        departure = _parse_departure(body.get("departure"))
        load_lb = _parse_load(body.get("load_lb", 0))
        routes = body.get("routes") or []
        lines = []
        for line in routes[:4]:
            pts = [(float(p[0]), float(p[1])) for p in line]
            if len(pts) >= 2:
                lines.append(geo.downsample(pts, 400))
        if not lines:
            raise BadRequest("At least one route line is required.")
        return JsonResponse(heatmap.build(lines, departure, load_lb))
    except BadRequest as exc:
        return _error(str(exc))
    except (TypeError, ValueError, IndexError):
        return _error("Route lines must be lists of [lat, lon] pairs.")
    except weather.WeatherError as exc:
        return _error(str(exc), 503)
    except Exception:  # pragma: no cover
        log.exception("heatmap failed")
        return _error("Something went wrong while building the heatmap.", 500)
