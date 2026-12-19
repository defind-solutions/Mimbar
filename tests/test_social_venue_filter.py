import unittest
import sys
from pathlib import Path

# Make the repository root importable when this file is executed directly by Actions.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.collect_public_social_events import (has_foreign_venue, extract_brunei_venue, has_only_past_explicit_gregorian_dates, extract_dates, is_login_gated_redirect, is_event_post_url, canonical_candidate_url, TODAY)


class ForeignVenueFilterTests(unittest.TestCase):
    def test_explicit_foreign_venue_is_rejected(self):
        self.assertTrue(has_foreign_venue(
            "Malam Mahabbah 📍 Dewan Masjid Al Majidi, Kedah"
        ))

    def test_brunei_venue_with_malaysian_speaker_is_not_rejected(self):
        self.assertFalse(has_foreign_venue(
            "Ceramah khas 📍 Masjid Omar Ali Saifuddien, Brunei. "
            "Penceramah: Ustaz jemputan dari Malaysia"
        ))

    def test_brunei_venue_with_incidental_foreign_reference_is_not_rejected(self):
        self.assertFalse(has_foreign_venue(
            "Kuliah Maghrib. Tempat: Masjid Kampong Kilanas, Brunei. "
            "Penceramah pernah belajar di Kuala Lumpur."
        ))

    def test_explicit_foreign_location_field_is_rejected(self):
        self.assertTrue(has_foreign_venue(
            "Program ilmu. Lokasi: Masjid Al-Kauthar, Tawau, Sabah. "
            "Bersama: Ustaz tempatan"
        ))

    def test_foreign_speaker_without_foreign_venue_is_not_rejected(self):
        self.assertFalse(has_foreign_venue(
            "Ceramah di Masjid Kampong Kilanas, Brunei. "
            "Speaker: Malaysian scholar"
        ))

    def test_brunei_venue_is_extracted_from_labelled_segment(self):
        venue = extract_brunei_venue(
            "Kuliah Maghrib 📍 Masjid Omar Ali Saifuddien, Bandar Seri Begawan, Brunei. "
            "Bersama: Ustaz jemputan dari Malaysia",
            __import__("re").compile(r"Brunei|Bandar Seri Begawan", __import__("re").I),
            []
        )
        self.assertIn("Masjid Omar Ali Saifuddien", venue)

    def test_stale_gregorian_date_blocks_inferred_future_date(self):
        post = (
            "PROGRAM CERAMAH KHAS KALAM ILAHI: SYIFA UNTUK PENYAKIT HATI "
            "Khamis, 15 Ramadan 1447H bersamaan 05 Mac 2026M "
            "9:00 hingga selesai. Tempat: Masjid Omar Ali Saifuddien, "
            "Bandar Seri Begawan, Brunei."
        )
        self.assertTrue(has_only_past_explicit_gregorian_dates(post))

    def test_past_gregorian_date_range_blocks_inferred_future_date(self):
        post = (
            "Program Brunei Peduli Palestin 5-6 Ramadhan 1445H "
            "bersamaan 16-17 Mac 2024 di Dewan Mahkota, Times Hotel."
        )
        self.assertTrue(has_only_past_explicit_gregorian_dates(post))

    def test_telegram_malay_weekday_cue_recognises_explicit_event_date(self):
        post = "Kuliah Maghrib Jumaat | 18 Disember 2026 | 5:00 Petang 📍 Masjid Omar Ali Saifuddien, Bandar Seri Begawan, Brunei"
        self.assertEqual(extract_dates(post), [__import__("datetime").date(2026, 12, 18)])

    def test_telegram_malay_time_of_day_cue_recognises_explicit_event_date(self):
        post = "Ceramah | 20 Disember 2026 | 8:30 Malam 📍 Masjid, Brunei"
        self.assertEqual(extract_dates(post), [__import__("datetime").date(2026, 12, 20)])

    def test_future_explicit_gregorian_date_is_not_blocked(self):
        post = f"Ceramah pada {(TODAY + __import__('datetime').timedelta(days=1)).strftime('%d %B %Y')}M di Masjid, Brunei."
        self.assertFalse(has_only_past_explicit_gregorian_dates(post))

    def test_foreign_venue_is_not_extracted_as_brunei(self):
        venue = extract_brunei_venue(
            "Ceramah 📍 Surau Nurul Ehsan, Selangor",
            __import__("re").compile(r"Brunei|Bandar Seri Begawan", __import__("re").I),
            []
        )
        self.assertEqual(venue, "")

    def test_instagram_login_redirect_is_not_readable_profile(self):
        self.assertTrue(is_login_gated_redirect(
            "https://www.instagram.com/pdi_kheu/",
            "https://www.instagram.com/accounts/login/?next=https%3A%2F%2Fwww.instagram.com%2Fpdi_kheu%2F"
        ))

    def test_facebook_checkpoint_redirect_is_login_gated(self):
        self.assertTrue(is_login_gated_redirect(
            "https://www.facebook.com/kheu.brunei/",
            "https://www.facebook.com/checkpoint/"
        ))

    def test_x_login_flow_redirect_is_login_gated(self):
        self.assertTrue(is_login_gated_redirect(
            "https://x.com/pdibrunei",
            "https://x.com/i/flow/login"
        ))

    def test_normal_public_profile_is_not_login_gated(self):
        self.assertFalse(is_login_gated_redirect(
            "https://www.youtube.com/@JMKBrunei",
            "https://www.youtube.com/@JMKBrunei"
        ))

    def test_candidate_url_preserves_youtube_video_id(self):
        url = canonical_candidate_url("https://www.youtube.com/watch?v=abc123&list=PLxyz&utm_source=test")
        self.assertEqual(url, "https://www.youtube.com/watch?v=abc123")
        self.assertTrue(is_event_post_url(url))

    def test_candidate_url_preserves_facebook_photo_id(self):
        url = canonical_candidate_url("https://www.facebook.com/photo.php?fbid=12345&set=a.9&utm_source=test")
        self.assertEqual(url, "https://www.facebook.com/photo.php?fbid=12345")
        self.assertTrue(is_event_post_url(url))

    def test_candidate_url_preserves_facebook_story_id(self):
        url = canonical_candidate_url("https://www.facebook.com/story.php?story_fbid=12345&id=678&utm_source=test")
        self.assertEqual(url, "https://www.facebook.com/story.php?story_fbid=12345")
        self.assertTrue(is_event_post_url(url))

    def test_candidate_url_removes_tracking_query(self):
        self.assertEqual(
            canonical_candidate_url("https://www.youtube.com/@JMKBrunei?si=tracking"),
            "https://www.youtube.com/@JMKBrunei"
        )

    def test_youtube_watch_without_video_id_is_not_a_post(self):
        self.assertFalse(is_event_post_url("https://www.youtube.com/watch"))

    def test_youtube_watch_with_video_id_is_a_post(self):
        self.assertTrue(is_event_post_url("https://www.youtube.com/watch?v=abc123"))

    def test_youtube_shorts_with_video_id_is_a_post(self):
        self.assertTrue(is_event_post_url("https://www.youtube.com/shorts/abc123"))


    def test_telegram_calendar_emoji_cue_recognises_past_event_date(self):
        post = "Peringatan 📆 25hb Nov 2023. Majlis Ilmu 2023 di Dewan Plenary, Berakas."
        self.assertEqual(
            extract_dates(post, include_out_of_window=True),
            [__import__("datetime").date(2023, 11, 25)]
        )
        self.assertTrue(has_only_past_explicit_gregorian_dates(post))

    def test_telegram_calendar_emoji_cue_recognises_future_event_date(self):
        post = "Kuliah Maghrib 📅 17 Disember 2026, 7:30 malam di Masjid, Brunei."
        self.assertEqual(
            extract_dates(post),
            [__import__("datetime").date(2026, 12, 17)]
        )


if __name__ == "__main__":
    unittest.main()
