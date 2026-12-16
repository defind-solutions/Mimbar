#!/usr/bin/env python3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from collect_public_social_events import TelegramParser


class TelegramPosterParserTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
