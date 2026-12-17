#!/usr/bin/env python3
import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from scripts.event_status import event_is_expired


class OfficialEventExpiryTests(unittest.TestCase):
    TZ = dt.timezone(dt.timedelta(hours=8))

    def at(self, hour, minute=0):
        return dt.datetime(2026, 12, 17, hour, minute, tzinfo=self.TZ)

    def test_same_day_event_before_start_remains_active(self):
        event = {"eventDate": "2026-12-17", "time": "7.45 pagi"}
        self.assertFalse(event_is_expired(event, self.at(7, 44)))

    def test_same_day_event_after_start_without_end_is_not_claimed_as_running(self):
        event = {"eventDate": "2026-12-17", "time": "7.45 pagi"}
        self.assertTrue(event_is_expired(event, self.at(7, 46)))

    def test_same_day_event_remains_active_until_explicit_end(self):
        event = {"eventDate": "2026-12-17", "startTime": "08:30", "endTime": "10:00"}
        self.assertFalse(event_is_expired(event, self.at(9, 30)))
        self.assertTrue(event_is_expired(event, self.at(10, 0)))

    def test_future_event_remains_active(self):
        event = {"eventDate": "2026-12-18", "startTime": "08:30", "endTime": "11:00"}
        self.assertFalse(event_is_expired(event, self.at(14)))

    def test_all_day_event_remains_active_on_event_date(self):
        event = {"eventDate": "2026-12-17", "allDay": True}
        self.assertFalse(event_is_expired(event, self.at(23, 59)))

    def test_24_hour_clock_start_time_is_parsed(self):
        event = {"eventDate": "2026-12-17", "startTime": "13:30"}
        self.assertFalse(event_is_expired(event, self.at(13, 29)))
        self.assertTrue(event_is_expired(event, self.at(13, 30)))

    def test_24_hour_clock_end_time_is_parsed(self):
        event = {"eventDate": "2026-12-17", "startTime": "13:00", "endTime": "15:30"}
        self.assertFalse(event_is_expired(event, self.at(15, 29)))
        self.assertTrue(event_is_expired(event, self.at(15, 30)))

    def test_previous_day_event_is_expired(self):
        event = {"eventDate": "2026-12-16", "startTime": "08:30"}
        self.assertTrue(event_is_expired(event, self.at(9)))


if __name__ == "__main__":
    unittest.main()
