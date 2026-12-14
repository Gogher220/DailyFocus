"""Unit tests for DailyFocus universal scheduling engine, harmonious palette, and daily quotes."""

from __future__ import annotations

import json
import unittest
from datetime import date, datetime
from pathlib import Path

from src.models import CalendarEvent, TZ_LOCAL, pick_harmonious_color
from src.quotes import get_quote_for_date, load_quotes
from src.scheduler import build_snapshot, compute_progress, format_countdown, format_duration_brief

SCHEDULE_PATH = Path(__file__).resolve().parent.parent / "data" / "schedule.json"


class TestDailyFocusCore(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        raw = json.loads(SCHEDULE_PATH.read_text(encoding="utf-8"))
        cls.events = [e for item in raw["events"] if (e := CalendarEvent.from_dict(item))]
        cls.quotes = load_quotes()

    def test_demo_schedule_loaded(self) -> None:
        self.assertGreaterEqual(len(self.events), 10)

    def test_active_now_and_next_calculation(self) -> None:
        now = datetime(2026, 12, 14, 10, 40, 0, tzinfo=TZ_LOCAL)
        snap = build_snapshot(self.events, now=now)
        self.assertEqual(len(snap.current_events), 1)
        cur = snap.current_events[0]
        self.assertIn("算法", cur.title)
        self.assertEqual(cur.end_time_label, "11:30")
        self.assertAlmostEqual(compute_progress(cur.start_dt, cur.end_dt, now), 30 / 80, places=4)
        self.assertIsNotNone(snap.next_event)
        self.assertIn("午餐", snap.next_event.title)

    def test_free_gap_detection(self) -> None:
        now = datetime(2026, 12, 14, 10, 5, 0, tzinfo=TZ_LOCAL)
        snap = build_snapshot(self.events, now=now)
        self.assertEqual(len(snap.current_events), 0)
        self.assertIsNotNone(snap.free_until)
        self.assertEqual(snap.free_until.strftime("%H:%M"), "10:10")

    def test_deterministic_daily_quotes(self) -> None:
        self.assertGreaterEqual(len(self.quotes), 40)
        q0, idx0 = get_quote_for_date(date(2026, 12, 14), self.quotes)
        q1, idx1 = get_quote_for_date(date(2026, 12, 15), self.quotes)
        self.assertEqual(idx0, 0)
        self.assertEqual(idx1, 1)
        self.assertNotEqual(q0.id, q1.id)

    def test_harmonious_color_assignment(self) -> None:
        self.assertEqual(pick_harmonious_color("个人生活与健康", 0), "#D4A548")
        self.assertEqual(pick_harmonious_color("学期课程复习", 1), "#4FA882")
        self.assertEqual(pick_harmonious_color("AI科研与开发", 2), "#4B8BBE")

    def test_formatting_helpers(self) -> None:
        self.assertEqual(format_duration_brief(5400), "1小时30分")
        self.assertEqual(format_duration_brief(1800), "30分钟")
        self.assertEqual(format_countdown(3665), "1小时 01分 05秒")


if __name__ == "__main__":
    unittest.main()
