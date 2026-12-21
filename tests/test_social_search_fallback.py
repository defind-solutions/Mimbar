#!/usr/bin/env python3
"""Tests for resilient public social search fallback."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "collect_public_social_events",
    ROOT / "scripts" / "collect_public_social_events.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SearchFallbackTests(unittest.TestCase):
    def test_fallback_is_enabled_for_first_eight_search_timeouts(self):
        for failures in range(1, 9):
            with self.subTest(failures=failures):
                self.assertTrue(MODULE.should_use_rss_fallback(failures))

    def test_fallback_stops_after_eight_failures(self):
        self.assertFalse(MODULE.should_use_rss_fallback(9))
        self.assertFalse(MODULE.should_use_rss_fallback(29))

    def test_no_failure_does_not_trigger_fallback(self):
        self.assertFalse(MODULE.should_use_rss_fallback(0))


if __name__ == "__main__":
    unittest.main()
