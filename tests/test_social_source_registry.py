#!/usr/bin/env python3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from collect_public_social_events import canonical_candidate_url, social_source_url


class SocialSourceRegistryTests(unittest.TestCase):
    def test_prefers_exact_organisation_verified_url(self):
        source = {
            "platform": "youtube",
            "username": "old-handle",
            "url": "https://www.youtube.com/@pdikheu6477",
        }
        self.assertEqual(social_source_url(source), "https://www.youtube.com/@pdikheu6477")

    def test_falls_back_to_handle_when_no_valid_direct_url(self):
        source = {"platform": "x", "username": "pdibrunei"}
        self.assertEqual(social_source_url(source), "https://x.com/pdibrunei")

    def test_preserves_facebook_numeric_page_id(self):
        url = "https://www.facebook.com/profile.php?id=100064661200586&ref=share"
        self.assertEqual(
            canonical_candidate_url(url),
            "https://www.facebook.com/profile.php?id=100064661200586",
        )

    def test_rejects_unapproved_direct_url(self):
        source = {"platform": "youtube", "username": "pdikheu6477", "url": "https://example.com/not-pdi"}
        self.assertEqual(social_source_url(source), "https://www.youtube.com/@pdikheu6477")


if __name__ == "__main__":
    unittest.main()
