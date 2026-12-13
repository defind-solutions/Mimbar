import unittest

from scripts.collect_public_social_events import has_foreign_venue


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


if __name__ == "__main__":
    unittest.main()
