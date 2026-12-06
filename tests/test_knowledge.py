import sys, unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.knowledge import KnowledgeBase

KB = KnowledgeBase.load()
TZ = ZoneInfo("America/Chicago")


class HoursTests(unittest.TestCase):
    def test_sunday_closed(self):
        sunday = datetime(2026, 12, 6, 12, 0, tzinfo=TZ)  # a Sunday
        self.assertIn("closed on Sundays", KB.hours_today(sunday))
        self.assertFalse(KB.is_open_now(sunday))

    def test_saturday_hours(self):
        self.assertIn("10:00 AM", KB.hours_for_day("saturday"))
        sat_noon = datetime(2026, 12, 5, 12, 0, tzinfo=TZ)  # a Saturday
        self.assertTrue(KB.is_open_now(sat_noon))

    def test_weekday_evening_closed(self):
        mon_late = datetime(2026, 12, 7, 19, 0, tzinfo=TZ)  # Monday 7pm
        self.assertFalse(KB.is_open_now(mon_late))


class ProductTests(unittest.TestCase):
    def test_find_harmonica(self):
        hits = KB.find_products("do you have a harmonica?")
        self.assertTrue(hits and "Harmonica" in hits[0].name)

    def test_sold_out_flag(self):
        hits = KB.find_products("christmas cookie cutters")
        self.assertTrue(hits)
        self.assertIn("sold out", KB.describe_product(hits[0]))

    def test_price_in_description(self):
        hits = KB.find_products("music stand")
        self.assertIn("$42.99", KB.describe_product(hits[0]))


class OrderTests(unittest.TestCase):
    def test_extract_spaced_id(self):
        self.assertEqual(KB.extract_order_id("my order is HHF 1001"), "HHF-1001")

    def test_extract_bare_digits_with_context(self):
        self.assertEqual(KB.extract_order_id("order 1004 please"), "HHF-1004")

    def test_unknown_order(self):
        self.assertIsNone(KB.extract_order_id("order 9999"))
        self.assertIsNone(KB.order_status("HHF-9999"))

    def test_status_text(self):
        self.assertIn("shipped", KB.order_status("HHF-1001"))


if __name__ == "__main__":
    unittest.main()
