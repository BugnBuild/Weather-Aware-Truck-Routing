import json
from datetime import datetime, timedelta, timezone
from unittest import mock

from django.test import SimpleTestCase, override_settings

from routing import geo
from routing.ors import Place, RawRoute


def _raw(offset):
    pts = [(40.0 + offset, -90.0 + i * 0.1) for i in range(25)]
    cum = geo.cumulative_miles(pts)
    return RawRoute(pts, [c / cum[-1] * 3 * 3600 for c in cum], cum[-1], 3 * 3600 + offset * 1000)


def _calm(locs):
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    n = 24 * 16
    s = {"start": start.isoformat(), "wind_mph": [8.0] * n, "gust_mph": [12.0] * n,
         "rain_in_hr": [0.0] * n, "snow_in_hr": [0.0] * n}
    return {(round(a, 2), round(b, 2)): s for a, b in locs}


@override_settings(ORS_API_KEY="test")
class PlanApi(SimpleTestCase):
    def setUp(self):
        self.dep = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()

    def post(self, url, body):
        return self.client.post(url, json.dumps(body), content_type="application/json")

    def test_plan_returns_three_ranked_routes(self):
        with mock.patch("routing.ors.geocode", side_effect=[Place("A", 40, -90), Place("B", 40, -87.6)]), \
             mock.patch("routing.ors.get_routes", return_value=[_raw(0), _raw(0.2), _raw(0.4)]), \
             mock.patch("routing.weather.fetch_series", side_effect=_calm):
            resp = self.post("/api/plan/", {"origin": "A", "destination": "B", "departure": self.dep,
                                            "load_lb": 30000, "interval_mi": 10})
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(len(data["routes"]), 3)
        self.assertEqual(data["recommended_id"], 0)  # all calm -> fastest wins
        self.assertEqual(sorted(r["rank"] for r in data["routes"]), [1, 2, 3])
        self.assertGreater(len(data["routes"][0]["checkpoints"]), 10)

    def test_rejects_bad_interval_and_past_departure(self):
        r1 = self.post("/api/plan/", {"origin": "A", "destination": "B", "departure": self.dep,
                                      "load_lb": 1, "interval_mi": 7})
        self.assertEqual(r1.status_code, 400)
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        r2 = self.post("/api/plan/", {"origin": "A", "destination": "B", "departure": past, "load_lb": 1})
        self.assertIn("past", r2.json()["error"])

    def test_heatmap_has_49_hours(self):
        line = [[40.0, -90.0 + i * 0.1] for i in range(25)]
        with mock.patch("routing.weather.fetch_series", side_effect=_calm):
            resp = self.post("/api/heatmap/", {"routes": [line], "departure": self.dep, "load_lb": 0})
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(len(data["hours"]), 49)
        self.assertEqual(len(data["layers"]["risk"][0]), len(data["points"]))
        self.assertLessEqual(len(data["points"]), 180)
        self.assertGreater(len(data["points"]), 20)
