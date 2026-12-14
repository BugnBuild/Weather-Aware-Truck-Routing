from django.test import SimpleTestCase

from routing.risk import Risk, apply_load_rules, assess, classify_rain, classify_snow, classify_wind


class WindBands(SimpleTestCase):
    def test_bands_and_edges(self):
        cases = [(0, Risk.LOW), (24.9, Risk.LOW), (25, Risk.MODERATE), (34.9, Risk.MODERATE),
                 (35, Risk.HIGH), (44.9, Risk.HIGH), (45, Risk.SEVERE), (54.9, Risk.SEVERE),
                 (55, Risk.NO_TRAVEL), (80, Risk.NO_TRAVEL)]
        for mph, expected in cases:
            with self.subTest(mph=mph):
                self.assertEqual(classify_wind(mph), expected)


class RainBands(SimpleTestCase):
    def test_bands_and_edges(self):
        cases = [(0, Risk.LOW), (0.099, Risk.LOW), (0.10, Risk.MODERATE), (0.25, Risk.HIGH),
                 (0.49, Risk.HIGH), (0.50, Risk.SEVERE), (1.00, Risk.SEVERE), (1.01, Risk.NO_TRAVEL)]
        for inches, expected in cases:
            with self.subTest(inches=inches):
                self.assertEqual(classify_rain(inches), expected)


class SnowBands(SimpleTestCase):
    def test_bands_and_edges(self):
        cases = [(0, Risk.LOW), (0.49, Risk.LOW), (0.5, Risk.MODERATE), (1.0, Risk.HIGH),
                 (2.0, Risk.SEVERE), (3.0, Risk.SEVERE), (3.01, Risk.NO_TRAVEL)]
        for inches, expected in cases:
            with self.subTest(inches=inches):
                self.assertEqual(classify_snow(inches), expected)


class LoadRules(SimpleTestCase):
    def test_any_load_no_travel_at_55(self):
        self.assertEqual(apply_load_rules(55, 0), Risk.NO_TRAVEL)

    def test_45_to_54_over_30k_is_no_travel(self):
        self.assertEqual(apply_load_rules(45, 30_001), Risk.NO_TRAVEL)
        self.assertEqual(apply_load_rules(54, 45_000), Risk.NO_TRAVEL)
        self.assertEqual(apply_load_rules(50, 30_000), Risk.LOW)  # exactly 30,000 is not "over"

    def test_35_to_44_over_40k_is_severe(self):
        self.assertEqual(apply_load_rules(35, 40_001), Risk.SEVERE)
        self.assertEqual(apply_load_rules(44, 40_000), Risk.LOW)
        self.assertEqual(apply_load_rules(34, 80_000), Risk.LOW)


class Combined(SimpleTestCase):
    def test_worst_factor_wins(self):
        a = assess(wind_mph=10, rain_in_hr=0.3, snow_in_hr=0, load_lb=10_000)
        self.assertEqual(a.level, Risk.HIGH)
        self.assertIn("Rain 0.30 in/hr", a.drivers)

    def test_load_escalates_wind(self):
        light = assess(40, 0, 0, 20_000)
        heavy = assess(40, 0, 0, 42_000)
        self.assertEqual(light.level, Risk.HIGH)
        self.assertEqual(heavy.level, Risk.SEVERE)
        self.assertTrue(any("lb load" in d for d in heavy.drivers))

    def test_calm_weather_has_no_drivers(self):
        a = assess(5, 0, 0, 40_000)
        self.assertEqual(a.level, Risk.LOW)
        self.assertEqual(a.drivers, [])
