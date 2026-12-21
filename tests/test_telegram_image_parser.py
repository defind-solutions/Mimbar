#!/usr/bin/env python3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from collect_public_social_events import (TelegramParser, telegram_ocr_batch_limit, telegram_message_priority, should_ocr_telegram_message, extract_relative_event_date, MAX_TELEGRAM_OCR_IMAGES, MAX_TELEGRAM_OCR_IMAGES_PER_CHANNEL)


class TelegramPosterParserTests(unittest.TestCase):
    def test_extracts_original_telegram_post_timestamp(self):
        raw = b"""<div class="tgme_widget_message_wrap">
          <div class="tgme_widget_message" data-post="sample/126">
            <a class="tgme_widget_message_date"><time datetime="2026-12-19T00:30:00+00:00">today</time></a>
            <div class="tgme_widget_message_text">Pengajian Fiqh akan diteruskan malam ini</div>
          </div></div>"""
        parser = TelegramParser()
        parser.feed(raw.decode())
        parser.close()
        self.assertEqual(parser.messages[0]["posted_at"], "2026-12-19T00:30:00+00:00")

    def test_resolves_malam_ini_from_recent_brunei_post_timestamp(self):
        import datetime as dt
        result = extract_relative_event_date(
            "Pengajian Fiqh akan diteruskan malam ini",
            "2026-12-19T00:30:00+00:00",
            today=dt.date(2026, 12, 19)
        )
        self.assertEqual(result, dt.date(2026, 12, 19))

    def test_resolves_esok_from_recent_brunei_post_timestamp(self):
        import datetime as dt
        result = extract_relative_event_date(
            "Pengajian Fiqh akan diteruskan esok",
            "2026-12-19T00:30:00+00:00",
            today=dt.date(2026, 12, 19)
        )
        self.assertEqual(result, dt.date(2026, 12, 20))

    def test_does_not_resolve_relative_date_from_old_or_timezone_naive_post(self):
        import datetime as dt
        self.assertIsNone(extract_relative_event_date(
            "Pengajian Fiqh malam ini", "2026-12-15T00:30:00+00:00",
            today=dt.date(2026, 12, 19)
        ))
        self.assertIsNone(extract_relative_event_date(
            "Pengajian Fiqh esok", "2026-12-19T00:30:00",
            today=dt.date(2026, 12, 19)
        ))

    def test_telegram_poster_request_sends_public_page_referer_and_image_accept(self):
        from collect_public_social_events import build_telegram_image_request
        url = "https://cdn5.telesco.pe/file/poster.jpg?token=example"
        request = build_telegram_image_request(url)
        self.assertEqual(request.get_header("Referer"), "https://t.me/")
        self.assertIn("image/", request.get_header("Accept"))
        self.assertIn("Chrome/", request.get_header("User-agent"))

    def test_extracts_photo_from_css_background(self):
        raw = b"""<div class="tgme_widget_message_wrap">
          <div class="tgme_widget_message" data-post="sample/123">
            <a class="tgme_widget_message_photo_wrap"
               style="background-image:url('https://cdn5.telesco.pe/file/poster.jpg')"></a>
          </div></div>"""
        parser = TelegramParser()
        parser.feed(raw.decode())
        parser.close()
        self.assertEqual(len(parser.messages), 1)
        self.assertEqual(parser.messages[0]["data_post"], "sample/123")
        self.assertEqual(parser.messages[0]["photo_urls"],
                         ["https://cdn5.telesco.pe/file/poster.jpg"])

    def test_srcset_density_descriptors_are_not_included_in_media_url(self):
        raw = b"""<div class="tgme_widget_message_wrap">
          <div class="tgme_widget_message" data-post="sample/127">
            <img srcset="https://cdn5.telesco.pe/file/poster-small.jpg?sig=abc 1x,
                         https://cdn5.telesco.pe/file/poster-large.jpg?sig=def 2x">
          </div></div>"""
        parser = TelegramParser()
        parser.feed(raw.decode())
        parser.close()
        self.assertEqual(parser.messages[0]["photo_urls"], [
            "https://cdn5.telesco.pe/file/poster-small.jpg?sig=abc",
            "https://cdn5.telesco.pe/file/poster-large.jpg?sig=def",
        ])

    def test_extracts_img_src_and_caption(self):
        raw = b"""<div class="tgme_widget_message_wrap">
          <div class="tgme_widget_message" data-post="sample/124">
            <div class="tgme_widget_message_text">Kuliah Maghrib</div>
            <img src="https://cdn5.telesco.pe/file/kuliah.png">
          </div></div>"""
        parser = TelegramParser()
        parser.feed(raw.decode())
        parser.close()
        self.assertEqual(parser.messages[0]["text"], "Kuliah Maghrib")
        self.assertIn("https://cdn5.telesco.pe/file/kuliah.png",
                      parser.messages[0]["photo_urls"])

    def test_keeps_photo_only_messages_for_ocr(self):
        raw = b"""<div class="tgme_widget_message_wrap">
          <div class="tgme_widget_message" data-post="sample/125">
            <img src="https://cdn5.telesco.pe/file/invitation.jpg">
          </div></div>"""
        parser = TelegramParser()
        parser.feed(raw.decode())
        parser.close()
        self.assertEqual(len(parser.messages), 1)
        self.assertEqual(parser.messages[0]["text"], "")
        self.assertEqual(len(parser.messages[0]["photo_urls"]), 1)

    def test_does_not_roll_forward_year_after_poster_comma(self):
        from collect_public_social_events import extract_dates
        text = "Tarikh: 26hb.Mei,2019M. Kuliah Subuh di Masjid Universiti UBD."
        self.assertEqual(extract_dates(text), [])

    def test_does_not_roll_forward_malay_february_spelling(self):
        from collect_public_social_events import extract_dates
        text = "Tarikh: 23hb Februari 2024. Kuliah Maghrib di Masjid Jangsak."
        self.assertEqual(extract_dates(text), [])

    def test_rejects_malformed_long_year_instead_of_inference(self):
        from collect_public_social_events import extract_dates
        text = "Jadual Kuliah Selepas Maghrib 09hb March 20120M di Masjid Jangsak."
        self.assertEqual(extract_dates(text), [])

    def test_suppresses_unqualified_ocr_date_when_only_historical_year_is_present(self):
        from collect_public_social_events import has_stale_year_without_explicit_future_event_date
        poster = "Jadual kuliah 7 Mac 2025 Masjid Kampong Tanah Jambu. Siri seterusnya 9 Mac."
        self.assertTrue(has_stale_year_without_explicit_future_event_date(poster))

    def test_allows_explicit_future_event_date_despite_historical_reference(self):
        from collect_public_social_events import has_stale_year_without_explicit_future_event_date
        poster = "Poster lama 7 Mac 2025. Program baharu akan berlangsung 9 Mac 2027 di Masjid Jangsak."
        self.assertFalse(has_stale_year_without_explicit_future_event_date(poster))

    def test_suppresses_malay_m_suffix_historical_year(self):
        from collect_public_social_events import has_stale_year_without_explicit_future_event_date
        poster = "Jadual kuliah 7 Mac 2025M Masjid Kampong Tanah Jambu. Siri seterusnya 9 Mac."
        self.assertTrue(has_stale_year_without_explicit_future_event_date(poster))

    def test_allows_explicit_future_m_suffix_year_with_historical_reference(self):
        from collect_public_social_events import has_stale_year_without_explicit_future_event_date
        poster = "Poster lama 7 Mac 2025M. Program baharu 9 Mac 2027M di Masjid Jangsak."
        self.assertFalse(has_stale_year_without_explicit_future_event_date(poster))

    def test_rejects_yearless_gregorian_date_paired_with_hijri_month(self):
        from collect_public_social_events import has_hijri_month_without_explicit_gregorian_year
        text = "Program sepanjang Ramadhan: 1hb Jun / 6 Ramadhan. Kuliah Ramadhan di Masjid Hassanal Bolkiah Pekan Tutong."
        self.assertTrue(has_hijri_month_without_explicit_gregorian_year(text))

    def test_allows_hijri_month_when_gregorian_year_is_explicit(self):
        from collect_public_social_events import has_hijri_month_without_explicit_gregorian_year
        text = "Program 1 Mac 2027 / 6 Ramadhan 1448H di Masjid Universiti."
        self.assertFalse(has_hijri_month_without_explicit_gregorian_year(text))

    def test_rejects_historical_gregorian_year_outside_2000s(self):
        from collect_public_social_events import has_stale_year_without_explicit_future_event_date
        text = "Pada 29 Mei 1453, Konstantinopel ditawan. Kuliah Masjid berlangsung 29 Mei."
        self.assertTrue(has_stale_year_without_explicit_future_event_date(text))

    def test_rejects_unreadable_ocr_title(self):
        from collect_public_social_events import is_readable_event_title
        self.assertFalse(is_readable_event_title("Info Mj jk as a Hem k ait PNS Yt Ta Re ial"))
        self.assertFalse(is_readable_event_title("D) IA YL fh dy ita a2 Jumaat Gr Se Neen SS"))
        self.assertTrue(is_readable_event_title("Kuliah Maghrib Perdana Asas Fardhu Ain"))

    def test_event_like_messages_are_prioritised_for_ocr(self):
        messages = [
            {"text": "Photo of a meeting", "photo_urls": ["poster-a"]},
            {"text": "", "photo_urls": ["poster-b"]},
            {"text": "Kuliah Maghrib akan berlangsung pada 20 Disember", "photo_urls": ["poster-c"]},
            {"text": "Kuliah Maghrib", "photo_urls": ["poster-d"]},
            {"text": "Unrelated photo", "photo_urls": []},
        ]
        ordered = sorted(messages, key=telegram_message_priority)
        self.assertEqual(ordered[0]["text"], "Kuliah Maghrib akan berlangsung pada 20 Disember")
        self.assertEqual(ordered[1]["text"], "Kuliah Maghrib")
        self.assertEqual(ordered[2]["text"], "")

    def test_ocr_skips_irrelevant_captioned_photos_but_keeps_event_and_poster_only_posts(self):
        self.assertFalse(should_ocr_telegram_message({
            "text": "Photo of a meeting room", "photo_urls": ["unrelated.jpg"]
        }))
        self.assertTrue(should_ocr_telegram_message({
            "text": "Kuliah Maghrib akan berlangsung esok", "photo_urls": ["event.jpg"]
        }))
        self.assertTrue(should_ocr_telegram_message({
            "text": "", "photo_urls": ["poster-only.jpg"]
        }))
        self.assertFalse(should_ocr_telegram_message({
            "text": "Kuliah Maghrib", "photo_urls": []
        }))

    def test_message_priority_normalizes_repeated_whitespace(self):
        normal = {"text": "Majlis ilmu akan berlangsung pada 20 Disember", "photo_urls": ["a"]}
        spaced = {"text": "Majlis   ilmu akan berlangsung pada 20 Disember", "photo_urls": ["b"]}
        self.assertEqual(telegram_message_priority(spaced), telegram_message_priority(normal))

    def test_ocr_budget_expanded_for_poster_only_announcements(self):
        self.assertEqual(MAX_TELEGRAM_OCR_IMAGES, 900)
        self.assertEqual(MAX_TELEGRAM_OCR_IMAGES_PER_CHANNEL, 135)

    def test_ocr_batch_respects_global_and_per_channel_budgets(self):
        self.assertEqual(telegram_ocr_batch_limit(100, 20, 3), 3)
        self.assertEqual(telegram_ocr_batch_limit(2, 20, 3), 2)
        self.assertEqual(telegram_ocr_batch_limit(100, 1, 3), 1)
        self.assertEqual(telegram_ocr_batch_limit(0, 20, 3), 0)

if __name__ == "__main__":
    unittest.main()
