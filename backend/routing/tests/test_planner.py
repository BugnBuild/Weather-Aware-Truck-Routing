from datetime import datetime, timedelta, timezone
from unittest import mock

from django.test import SimpleTestCase

from routing import geo, planner
from routing.ors import RawRoute, parse_feature
from routing.planner import Checkpoint, rank_key, risk_miles


def _cp(mile, level, score):
    return Checkpoint(mile, 0, 0, datetime.now(timezone.utc), {}, {"level": level, "score": score})


def _route(name, no_travel=0, severe=0, high=0, avg=0.0, dur=3600):
    return {"name": name, "risk_miles": {"LOW": 0, "MODERATE": 0, "HIGH": high, "SEVERE": severe,
                                         "NO_TRAVEL": no_travel}, "avg_risk": avg, "duration_s": dur}


class Geometry(SimpleTestCase):
    def test_checkpoint_miles_include_both_ends(self):
        self.assertEqual(geo.checkpoint_miles(60, 25), [0.0, 25, 50, 60])
        self.assertEqual(geo.checkpoint_miles(50.2, 25), [0.0, 25, 50.2])  # no sliver at 50

    def test_haversine_known_distance(self):
        # Chicago -> Indianapolis is ~165 miles as the crow flies
        d = geo.haversine_mi((41.8781, -87.6298), (39.7684, -86.1581))
        self.assertAlmostEqual(d, 165, delta=3)


class MileAccounting(SimpleTestCase):
    def test_each_mile_takes_nearest_checkpoint(self):
        cps = [_cp(0, "LOW", 0), _cp(25, "SEVERE", 3), _cp(50, "LOW", 0), _cp(60, "LOW", 0)]
        miles, avg, unknown = risk_miles(cps, 60)
        self.assertEqual(miles["SEVERE"], 25.0)  # 12.5 .. 37.5
        self.assertEqual(miles["LOW"], 35.0)
        self.assertAlmostEqual(avg, 3 * 25 / 60, places=3)
        self.assertEqual(unknown, 0)

    def test_missing_forecast_is_reported_not_counted(self):
        cps = [_cp(0, "LOW", 0), Checkpoint(10, 0, 0, datetime.now(timezone.utc), None, None)]
        miles, avg, unknown = risk_miles(cps, 10)
        self.assertEqual(unknown, 5.0)
        self.assertEqual(miles["LOW"], 5.0)


class Ranking(SimpleTestCase):
    def test_order_follows_the_brief(self):
        routes = [
            _route("fast but severe", severe=10, dur=1000),
            _route("more high", high=30, dur=2000),
            _route("less high", high=5, avg=1.5, dur=9000),
            _route("no travel", no_travel=1, dur=500),
        ]
        ordered = [r["name"] for r in sorted(routes, key=rank_key)]
        self.assertEqual(ordered, ["less high", "more high", "fast but severe", "no travel"])

    def test_time_breaks_ties(self):
        slow, fast = _route("slow", avg=0.5, dur=5000), _route("fast", avg=0.5, dur=4000)
        self.assertEqual(sorted([slow, fast], key=rank_key)[0]["name"], "fast")

    def test_avg_risk_beats_time(self):
        safer, quicker = _route("safer", avg=0.2, dur=9000), _route("quicker", avg=0.9, dur=1000)
        self.assertEqual(sorted([quicker, safer], key=rank_key)[0]["name"], "safer")

    def test_explanation_mentions_the_reason(self):
        best, other = _route("Route A", high=0), _route("Route B", severe=20)
        self.assertIn("Route B has 20 more Severe miles", planner.explain(best, [other]))


class OrsParsing(SimpleTestCase):
    def test_step_durations_drive_vertex_times(self):
        # Two equal-length legs; the second is 3x slower.
        feature = {
            "geometry": {"coordinates": [[0, 0], [0, 1], [0, 2]]},
            "properties": {
                "summary": {"distance": 222_390, "duration": 4000},
                "segments": [{"steps": [
                    {"way_points": [0, 1], "duration": 1000},
                    {"way_points": [1, 2], "duration": 3000},
                    {"way_points": [2, 2], "duration": 0},
                ]}],
            },
        }
        r = parse_feature(feature)
        self.assertEqual(r.points[1], (1, 0))
        self.assertAlmostEqual(r.seconds_at_vertex[1], 1000)
        self.assertAlmostEqual(r.seconds_at_vertex[2], 4000)


class PlanEndToEnd(SimpleTestCase):
    def test_eta_uses_forecast_hour_at_checkpoint(self):
        """A storm arriving 2 h after departure must hit the late checkpoint only."""
        dep = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        pts = [(40.0, -90.0 + i * 0.1) for i in range(30)]
        cum = geo.cumulative_miles(pts)
        raw = RawRoute(pts, [c / cum[-1] * 4 * 3600 for c in cum], cum[-1], 4 * 3600)

        start = dep.replace(hour=0)
        def fake_series(locs):
            hours = 24 * 3
            idx_storm = int((dep - start).total_seconds() // 3600) + 2
            wind = [10.0] * hours
            for h in range(idx_storm, hours):
                wind[h] = 50.0
            s = {"start": start.isoformat(), "wind_mph": wind, "gust_mph": wind,
                 "rain_in_hr": [0.0] * hours, "snow_in_hr": [0.0] * hours}
            return {(round(a, 2), round(b, 2)): s for a, b in locs}

        with mock.patch("routing.weather.fetch_series", side_effect=fake_series):
            result = planner.plan([raw], dep, load_lb=35_000, interval_mi=25)

        cps = result["routes"][0]["checkpoints"]
        self.assertEqual(cps[0]["risk"]["level"], "LOW")
        self.assertEqual(cps[-1]["risk"]["level"], "NO_TRAVEL")  # 50 mph + >30k lb
        self.assertTrue(result["routes"][0]["recommended"])
