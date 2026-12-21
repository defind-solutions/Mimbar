#!/usr/bin/env python3
"""Collect dated Brunei Islamic event announcements from indexed official sources.
Only explicit event dates are accepted; publication dates are never treated as event dates.
"""
import datetime as dt
import hashlib
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

from event_status import event_is_expired

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "events.json"
CANDIDATES_OUT = ROOT / "event-candidates.json"
QUERIES = [
    'site:mora.gov.bn (ceramah OR tazkirah OR kuliah OR "Malam Munajat" OR masjid OR surau)',
    'site:kheu.gov.bn (ceramah OR tazkirah OR kuliah OR masjid OR surau OR musabaqah OR munajat)',
    'site:gov.bn Brunei masjid (ceramah OR tazkirah OR kuliah OR munajat)',
    'site:survey.gov.bn (munajat OR tahlil OR surau OR ceramah OR tazkirah) Brunei',
    'site:unissa.edu.bn (ceramah OR tazkirah OR kuliah OR masjid OR "majlis ilmu")',
    'site:pelitabrunei.gov.bn (ceramah OR tazkirah OR kuliah OR "forum perdana" OR "majlis ilmu")'
]
TERMS = re.compile(r"ceramah|tazkirah|kuliah|majlis ilmu|munajat|masjid|surau|balai ibadat|forum perdana|kuliah subuh|kuliah maghrib|ceramah khas|tazkirah khas|program belia|khatam al-quran|tadarus|tilawah al-quran|pengukuhan aqidah", re.I)
MONTHS = {
    "januari":1,"january":1,"februari":2,"february":2,"mac":3,"march":3,
    "april":4,"mei":5,"may":5,"jun":6,"june":6,"julai":7,"july":7,
    "ogos":8,"august":8,"september":9,"oktober":10,"october":10,
    "november":11,"disember":12,"december":12,
}
DATE_PATTERNS = [
    re.compile(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b"),
    re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b"),
    re.compile(r"\b(\d{1,2})\s+(Januari|January|Februari|February|Mac|March|April|Mei|May|Jun|June|Julai|July|Ogos|August|September|Oktober|October|November|Disember|December)\s+(20\d{2})\b", re.I),
]
def parse_event_date(text):
    s = unescape(re.sub(r"<[^>]+>", " ", text or ""))
    for p in DATE_PATTERNS:
        for m in p.finditer(s):
            try:
                if p is DATE_PATTERNS[0]:
                    y, mo, d = map(int, m.groups())
                elif p is DATE_PATTERNS[1]:
                    d, mo, y = map(int, m.groups())
                else:
                    d, mon, y = m.groups(); mo = MONTHS[mon.lower()]; d=int(d); y=int(y)
                value = dt.date(y, mo, d)
                if 2025 <= y <= 2032:
                    return value.isoformat()
            except (ValueError, KeyError):
                pass
    return None


class MoraNewsLinkParser(HTMLParser):
    """Read first-party MORA WordPress article links and legacy announcement links."""
    NON_ARTICLE_PATHS = {
        "", "all-news", "category", "tag", "author", "page", "search",
        "ceramah-dan-kursus", "wp-admin", "wp-content", "wp-json",
    }

    def __init__(self):
        super().__init__(); self.links=[]; self.current=None

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        a=dict(attrs); href=a.get("href","").strip()
        parsed=urllib.parse.urlparse(href)
        host=(parsed.hostname or "").lower()
        parts=[part for part in parsed.path.split("/") if part]
        is_legacy=("Pengumuman.aspx?itemid=" in href or "Pengumuman.aspx%3fitemid=" in href)
        is_mora_article=(host in ("", "mora.gov.bn", "www.mora.gov.bn")
                         and len(parts)==1 and parts[0].lower() not in self.NON_ARTICLE_PATHS
                         and not parts[0].lower().startswith(("wp-", "feed")))
        if is_legacy or is_mora_article:
            self.current={"url":href,"title":""}

    def handle_data(self,data):
        if self.current is not None and data.strip():
            self.current["title"]=(self.current["title"]+" "+data.strip()).strip()

    def handle_endtag(self,tag):
        if tag=="a" and self.current is not None:
            if self.current["title"]:
                self.links.append(self.current)
            self.current=None

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent":"MIMBAR-Brunei-Events/1.0 (+https://defind-solutions.github.io/Mimbar/)"})
    with urllib.request.urlopen(req, timeout=10) as res:
        return res.read()

events = {}

# Official JAMA'AT RBAF calendar: dated Halaqah Jumaat entries published by
# the Brunei Ministry of Defence's Religious Affairs Directorate. The detail
# pages do not state a venue or speaker, so those fields are deliberately blank.
JAMAAT_EVENTS = [
    ("2026-12-18", "https://agamaabdb.mindef.gov.bn/mc-events/halaqah-jumaat/?mc_id=6"),
    ("2026-12-25", "https://agamaabdb.mindef.gov.bn/mc-events/halaqah-jumaat/?mc_id=7"),
    ("2027-01-01", "https://agamaabdb.mindef.gov.bn/mc-events/halaqah-jumaat/?mc_id=8"),
]
for event_date, source_url in JAMAAT_EVENTS:
    try:
        response = fetch(source_url).decode("utf-8", errors="replace")
        title_match = re.search(r"<title[^>]*>(.*?)</title>", response, re.I | re.S)
        page_title = unescape(re.sub(r"<[^>]+>", " ", title_match.group(1))).strip() if title_match else ""
        date_match = re.search(r"(\d{1,2})/(\d{1,2})/(20\d{2})", page_title)
        if "Halaqah Jumaat" not in page_title or not date_match:
            raise ValueError("Expected Halaqah Jumaat title and explicit date not found")
        # The WordPress calendar renders dates in US order (MM/DD/YYYY),
        # e.g. 12/18/2026. Treating the first field as day made every
        # December occurrence fail with "month must be in 1..12".
        month, day, year = map(int, date_match.groups())
        if dt.date(year, month, day).isoformat() != event_date:
            raise ValueError("Page date does not match the calendar occurrence")
        events["jamaat-halaqah-jumaat-" + event_date] = {
            "id": "jamaat-halaqah-jumaat-" + event_date.replace("-", ""),
            "contentType": "event", "published": False,
            "title": "Halaqah Jumaat", "eventDate": event_date, "endDate": event_date,
            "venue": "",
            "organiser": "Jabatanarah Agama Angkatan Bersenjata Diraja Brunei (JAMA'AT RBAF), Kementerian Pertahanan",
            "sourceName": "JAMA'AT RBAF — official Ministry of Defence calendar",
            "sourceUrl": source_url,
            "description": "Dated Halaqah Jumaat listing on the official JAMA'AT RBAF calendar. Venue and speaker are not specified on the event detail page.",
            "sourceTier": "official-government-calendar",
            "verificationStatus": "official-calendar-listing-venue-unspecified",
            "collectedAt": dt.datetime.now(dt.timezone.utc).isoformat()
        }
    except Exception as jamaat_exc:
        print("JAMA'AT calendar occurrence unavailable or unverified:", event_date, str(jamaat_exc)[:140])
# Explicitly verified event-calendar entries are kept as seeds so a temporary
# search-index outage cannot erase them from the published feed.
SEED_EVENTS = [
    {
        "id": "pelita-tazrah-masjid-20261205", "contentType": "event", "published": True,
        "title": "Cabaran Tazrah Edisi Masjid An-Na’im",
        "eventDate": "2026-12-05", "endDate": "2026-12-12", "allDay": True,
        "venue": "Masjid An-Na’im, RPN Kampong Panchor, Mengkubau",
        "organiser": "Tazrah Digital dengan kerjasama Jabatan Hal Ehwal Masjid, KHEU",
        "sourceName": "Pelita Brunei",
        "sourceUrl": "https://pelitabrunei.gov.bn/berita/nasional/aplikasi-tazrah-perkasa-pembelajaran-al-quran-melalui-teknologi",
        "description": "Program Cabaran Tazrah Edisi Masjid An-Na’im berlangsung 5 hingga 12 Disember 2026; sumber berita diterbitkan 5 Disember.",
        "sourceTier": "official-government-media", "verificationStatus": "official-report"
    },
    {
        "id": "web-survey-munajat-20261217", "contentType": "event", "published": True,
        "title": "Majlis Munajat, Membaca Surah Yaasin dan Tahlil Kementerian Pembangunan",
        "eventDate": "2026-12-17", "time": "7.45 pagi",
        "venue": "Surau, Tingkat 2, Kementerian Pembangunan",
        "organiser": "Jabatan Alam Sekitar, Taman dan Rekreasi (JASTRE) bersama Jabatan Ukur",
        "sourceName": "Jabatan Ukur (survey.gov.bn)",
        "sourceUrl": "https://www.survey.gov.bn/majlis-munajat-membaca-surah-yaasin-dan-tahlilkementerian-pembangunan-bagi-bulan-disember-2026/",
        "description": "Majlis Disember 2026; termasuk bacaan Surah Yaasin, Tahlil dan Doa Munajat.",
        "sourceTier": "official-government", "verificationStatus": "official"
    },
    {
        "id": "mod-munajat-20261224", "contentType": "event", "published": True,
        "title": "Majlis Munajat, Membaca Surah Yaa Siin dan Tahlil",
        "eventDate": "2026-12-24", "time": "8:30 pagi – 10:00 pagi",
        "startTime": "08:30", "endTime": "10:00",
        "venue": "Surau Kementerian Pembangunan",
        "organiser": "Jabatan Alam Sekitar, Taman dan Rekreasi; Jabatan Ukur",
        "sourceName": "Kementerian Pembangunan — event-specific announcement",
        "sourceUrl": "https://www.mod.gov.bn/event/majlis-munajat-membaca-surah-yaa-siin-dan-tahlil-9/",
        "description": "Event-specific Ministry of Development page confirms 24 December 2026, 8:30 am–10:00 am, at Surau Kementerian Pembangunan.",
        "sourceTier": "official-government-calendar",
        "verificationStatus": "official-event-detail"
    },
    {
        "id": "mod-munajat-20261231", "contentType": "event", "published": True,
        "title": "Majlis Munajat, Membaca Surah Yaa Siin dan Tahlil",
        "eventDate": "2026-12-31", "endDate": "2026-12-31",
        "time": "8:30 am – 10:00 am", "startTime": "08:30", "endTime": "10:00",
        "venue": "Surau Kementerian Pembangunan",
        "organiser": "Kementerian Pembangunan Negara Brunei Darussalam",
        "sourceName": "Kementerian Pembangunan — official event calendar",
        "sourceUrl": "https://www.mod.gov.bn/events/2026-12-31/",
        "description": "Official Ministry of Development calendar explicitly lists Majlis Munajat on 31 December 2026, 8:30 am–10:00 am at Surau Kementerian Pembangunan.",
        "sourceTier": "official-government-calendar",
        "verificationStatus": "official-calendar-listing"
    },
    {
        "id": "mora-belia-masjid-prihatin-20261206", "contentType": "event", "published": True,
        "title": "Majlis Perasmian Program Belia Masjid Prihatin 4.0: Tahaddu Tahabbu Edisi Khas 2026",
        "eventDate": "2026-12-06",
        "venue": "Masjid Pengiran Muda Abdul Malik, Kampung Tungku/Katok",
        "organiser": "Belia Ashabul Haliim bersama Belia Masjid Senegara",
        "sourceName": "MORA / KHEU",
        "sourceUrl": "https://www.mora.gov.bn/SitePages/Pengumuman.aspx?itemid=5102",
        "description": "Program kebajikan belia masjid yang melibatkan penyertaan belia masjid dari keempat-empat daerah.",
        "sourceTier": "official-government",
        "verificationStatus": "official-report"
    },
    {
        "id": "ubd-quranic-journey-20261218", "contentType": "event", "published": True,
        "title": "Quranic Journey",
        "eventDate": "2026-12-18", "endDate": "2026-12-18",
        "time": "8:30 pagi – 11:00 pagi", "startTime": "08:30", "endTime": "11:00",
        "venue": "Masjid Universiti, Universiti Brunei Darussalam, Jalan Tungku Link, Gadong, Brunei-Muara",
        "organiser": "Universiti Brunei Darussalam",
        "sourceName": "Universiti Brunei Darussalam — event-specific announcement",
        "sourceUrl": "https://ubd.edu.bn/em-events/quranic-journey-42/",
        "description": "Quranic Journey; UBD's event-specific announcement lists 8:30 am–11:00 am. The recurring series calendar separately lists 9:00 am–11:00 am; this occurrence uses the event-specific detail page.",
        "sourceTier": "official-university-calendar", "verificationStatus": "official-calendar-listing"
    },
    {
        "id": "ubd-quranic-journey-20261225", "contentType": "event", "published": True,
        "title": "Quranic Journey",
        "eventDate": "2026-12-25", "endDate": "2026-12-25",
        "time": "9:00 pagi – 11:00 pagi", "startTime": "09:00", "endTime": "11:00",
        "venue": "Masjid Universiti, Universiti Brunei Darussalam, Jalan Tungku Link, Gadong, Brunei-Muara",
        "organiser": "Universiti Brunei Darussalam",
        "sourceName": "Universiti Brunei Darussalam — Events Calendar",
        "sourceUrl": "https://ubd.edu.bn/event/quranic-journey-34/2026-12-25/",
        "description": "Quranic Journey; weekly event listed by UBD at Masjid Universiti.",
        "sourceTier": "official-university-calendar", "verificationStatus": "official-calendar-listing"
    },
    {
        "id": "ubd-quranic-journey-20270101", "contentType": "event", "published": True,
        "title": "Quranic Journey",
        "eventDate": "2027-01-01", "endDate": "2027-01-01",
        "time": "9:00 am – 11:00 am", "startTime": "09:00", "endTime": "11:00",
        "venue": "Masjid Universiti, Universiti Brunei Darussalam, Jalan Tungku Link, Gadong, Brunei-Muara",
        "organiser": "Universiti Brunei Darussalam",
        "sourceName": "Universiti Brunei Darussalam — Events Calendar",
        "sourceUrl": "https://ubd.edu.bn/series/quranic-journey/",
        "description": "Quranic Journey; 1 January 2027 occurrence explicitly listed on UBD's official series calendar.",
        "sourceTier": "official-university-calendar", "verificationStatus": "official-series-calendar-listing"
    },
    {
        "id": "ubd-quranic-journey-20270108", "contentType": "event", "published": True,
        "title": "Quranic Journey",
        "eventDate": "2027-01-08", "endDate": "2027-01-08",
        "time": "9:00 am – 11:00 am", "startTime": "09:00", "endTime": "11:00",
        "venue": "Masjid Universiti, Universiti Brunei Darussalam, Jalan Tungku Link, Gadong, Brunei-Muara",
        "organiser": "Universiti Brunei Darussalam",
        "sourceName": "Universiti Brunei Darussalam — Events Calendar",
        "sourceUrl": "https://ubd.edu.bn/series/quranic-journey/",
        "description": "Quranic Journey; 8 January 2027 occurrence explicitly listed on UBD's official series calendar.",
        "sourceTier": "official-university-calendar", "verificationStatus": "official-series-calendar-listing"
    },
    # Additional occurrences explicitly displayed on UBD's live event calendar
    # (not extrapolated from a weekly pattern).
    *[
        {
            "id": f"ubd-quranic-journey-{day.replace('-', '')}",
            "contentType": "event", "published": True,
            "title": "Quranic Journey",
            "eventDate": day, "endDate": day,
            "time": "9:00 am – 11:00 am", "startTime": "09:00", "endTime": "11:00",
            "venue": "Masjid Universiti, Universiti Brunei Darussalam, Jalan Tungku Link, Gadong, Brunei-Muara",
            "organiser": "Universiti Brunei Darussalam",
            "sourceName": "Universiti Brunei Darussalam — Events Calendar",
            "sourceUrl": (
                "https://ubd.edu.bn/tribe-events/list/?eventDisplay=past&tribe-bar-date=2027-03-07"
                if day <= "2027-03-05" else
                "https://ubd.edu.bn/tribe-events/list/?eventDisplay=past&tribe-bar-date=2027-03-17"
                if day <= "2027-03-12" else
                "https://ubd.edu.bn/tribe-events/list/?eventDisplay=past&tribe-bar-date=2027-05-29"
                if day <= "2027-05-28" else
                "https://ubd.edu.bn/tribe-events/list/?tribe-bar-date=2027-04-01"
                if day <= "2027-06-11" else
                "https://ubd.edu.bn/tribe-events/list/?tribe-bar-date=2027-06-01"
                if day <= "2027-08-13" else
                "https://ubd.edu.bn/tribe-events/category/special-event/list/?tribe-bar-date=2027-06-09"
                if day <= "2027-08-20" else
                "https://ubd.edu.bn/tribe-events/list/?eventDisplay=past&tribe-bar-date=2027-11-27"
                if day <= "2027-11-26" else
                "https://ubd.edu.bn/tribe-events/category/special-event/list/?tribe-bar-date=2027-11-18"
            ),
            "description": f"Quranic Journey; {day} occurrence explicitly displayed on UBD's official events calendar.",
            "sourceTier": "official-university-calendar",
            "verificationStatus": "official-calendar-listing"
        }
        for day in (
            "2027-01-15", "2027-01-22", "2027-01-29",
            "2027-02-05", "2027-02-12", "2027-02-19", "2027-02-26",
            "2027-03-05", "2027-03-12",
            # These later occurrences are individually visible on UBD's
            # official calendar result spanning 12 March–29 May 2027.
            "2027-03-19", "2027-03-26",
            "2027-04-02", "2027-04-09", "2027-04-16", "2027-04-23", "2027-04-30",
            "2027-05-07", "2027-05-14", "2027-05-21", "2027-05-28",
            # UBD's official April–June calendar result explicitly lists both June dates.
            "2027-06-04", "2027-06-11",
            # UBD's current June–August 2027 calendar result explicitly lists
            # these additional individual Quranic Journey occurrences.
            "2027-06-18", "2027-06-25",
            "2027-07-02", "2027-07-09", "2027-07-16",
            "2027-07-23", "2027-07-30", "2027-08-06",
            # UBD calendar search results explicitly list these later individual occurrences.
            "2027-08-13", "2027-08-20",
            # UBD's September–November result lists each of these individual sessions.
            "2027-09-10", "2027-09-17", "2027-09-24",
            "2027-10-01", "2027-10-08", "2027-10-15", "2027-10-22", "2027-10-29",
            "2027-11-05", "2027-11-12", "2027-11-19", "2027-11-26",
            # UBD's September–December result explicitly lists these December sessions.
            "2027-12-03", "2027-12-10", "2027-12-17",
            # UBD's November 2027 calendar view explicitly lists these further December sessions.
            "2027-12-24", "2027-12-31",
        )
    ],
    {
        "id": "bkishhb-noble-hair-chamber-isra-miraj-20270106",
        "contentType": "event", "published": True,
        "title": "Pembukaan Bilik Rambut Mulia Rasulullah ﷺ sempena Isra' & Mi'raj 1448H",
        "eventDate": "2027-01-06", "endDate": "2027-01-07",
        "time": "9:00 pagi – 5:00 petang", "startTime": "09:00", "endTime": "17:00",
        "venue": "Balai Khazanah Islam Sultan Haji Hassanal Bolkiah, Simpang 26, Jalan Pengiran Babu Raja, Bandar Seri Begawan BA2112, Brunei Darussalam",
        "organiser": "Balai Khazanah Islam Sultan Haji Hassanal Bolkiah, Jabatan Perdana Menteri",
        "sourceName": "BKISHHB — official 2027 opening schedule poster",
        "sourceUrl": "https://www.bkishhb.gov.bn/blog/2026/11/25/7329/",
        "description": "Official BKISHHB 2027 schedule poster lists public opening for Isra' & Mi'raj on Wednesday–Thursday, 6–7 January 2027, 9:00 am–5:00 pm. Ticket counter closes at 4:00 pm. The gallery is closed Friday 8 January.",
        "sourceTier": "official-government-calendar", "verificationStatus": "official-poster-verified"
    },
    {
        "id": "bkishhb-noble-hair-chamber-isra-miraj-20270109",
        "contentType": "event", "published": True,
        "title": "Pembukaan Bilik Rambut Mulia Rasulullah ﷺ sempena Isra' & Mi'raj 1448H",
        "eventDate": "2027-01-09", "endDate": "2027-01-09",
        "time": "9:00 pagi – 5:00 petang", "startTime": "09:00", "endTime": "17:00",
        "venue": "Balai Khazanah Islam Sultan Haji Hassanal Bolkiah, Simpang 26, Jalan Pengiran Babu Raja, Bandar Seri Begawan BA2112, Brunei Darussalam",
        "organiser": "Balai Khazanah Islam Sultan Haji Hassanal Bolkiah, Jabatan Perdana Menteri",
        "sourceName": "BKISHHB — official 2027 opening schedule poster",
        "sourceUrl": "https://www.bkishhb.gov.bn/blog/2026/11/25/7329/",
        "description": "Official BKISHHB 2027 schedule poster lists public opening on Saturday, 9 January 2027, 9:00 am–5:00 pm. Ticket counter closes at 4:00 pm.",
        "sourceTier": "official-government-calendar", "verificationStatus": "official-poster-verified"
    },

]
for seed in SEED_EVENTS:
    key = (seed["title"].lower(), seed["eventDate"], seed["sourceUrl"])
    events["|".join(key)] = dict(seed, collectedAt=dt.datetime.now(dt.timezone.utc).isoformat())


# Read MORA/KHEU's own latest-news listing directly, then open its public
# announcement pages. This is independent of search-engine indexing and
# preserves the original announcement URL for users to verify.
MORA_NEWS = "https://www.mora.gov.bn/"  # Homepage exposes the current news cards when /all-news/ times out.
try:
    listing_html = fetch(MORA_NEWS).decode("utf-8", errors="replace")
    parser = MoraNewsLinkParser()
    parser.feed(listing_html)
    seen_mora_urls = set()
    for item in parser.links:
        article_url = urllib.parse.urljoin(MORA_NEWS, item["url"])
        if article_url in seen_mora_urls:
            continue
        seen_mora_urls.add(article_url)
        try:
            article_html = fetch(article_url).decode("utf-8", errors="replace")
        except Exception as exc:
            print("MORA announcement unavailable:", article_url, str(exc)[:120])
            continue
        article_text = unescape(re.sub(r"<[^>]+>", " ", article_html))
        article_text = re.sub(r"\s+", " ", article_text).strip()
        title = re.sub(r"\s+", " ", item.get("title", "")).strip()
        if not title or not TERMS.search(title + " " + article_text[:1200]):
            continue
        # MORA's article opening paragraph states the actual programme/report
        # date in Gregorian form. The RSS publication date is never used.
        event_date = parse_event_date(article_text[:9000])
        if not event_date:
            continue
        stable_id = hashlib.sha256((title.lower() + "|" + event_date + "|" + article_url).encode("utf-8")).hexdigest()[:16]
        event_id = "mora-" + stable_id
        if "itemid=5100" in article_url:
            event_id = "mora-malam-munajat-258"
        elif "itemid=5102" in article_url:
            event_id = "mora-belia-masjid-prihatin-20261206"
        events[event_id] = {
            "id": event_id, "contentType": "event", "published": True,
            "title": title[:220], "eventDate": event_date,
            "venue": "", "organiser": "Kementerian Hal Ehwal Ugama / Pusat Da'wah Islamiah",
            "sourceName": "MORA / KHEU",
            "sourceUrl": article_url,
            "description": article_text[:360],
            "sourceTier": "official-mora-announcement",
            "verificationStatus": "official-announcement",
            "collectedAt": dt.datetime.now(dt.timezone.utc).isoformat()
        }
except Exception as exc:
    print("MORA latest-news listing unavailable:", str(exc)[:180])

# MORA's current WordPress news category is a separate, working discovery surface
# from the legacy SharePoint "Semua Berita" listing. Use RSS to discover article URLs,
# then require an explicit event date in the article body and keep the source URL.
MORA_RSS = "https://www.mora.gov.bn/category/news/feed/"
mora_rss_read = 0
mora_rss_articles_read = 0
try:
    rss_root = ET.fromstring(fetch(MORA_RSS))
    mora_rss_read = 1
    for item in rss_root.findall(".//item")[:40]:
        title = unescape(item.findtext("title") or "").strip()
        article_url = (item.findtext("link") or "").strip()
        if not article_url or not title or not TERMS.search(title):
            continue
        try:
            article_html = fetch(article_url).decode("utf-8", errors="replace")
        except Exception as exc:
            print("MORA RSS article unavailable:", article_url, str(exc)[:100])
            continue
        mora_rss_articles_read += 1
        article_text = unescape(re.sub(r"<[^>]+>", " ", article_html))
        article_text = re.sub(r"\s+", " ", article_text).strip()
        if not TERMS.search(title + " " + article_text[:1800]):
            continue
        # A report about a completed event is not a future event listing.
        if not re.search(r"akan\s+(?:diadakan|berlangsung|dijalankan)|dijadualkan|bakal\s+(?:diadakan|berlangsung)|will\s+(?:be held|take place)", article_text, re.I):
            continue
        event_date = parse_event_date(article_text[:12000])
        if not event_date:
            continue
        event_day = dt.date.fromisoformat(event_date)
        if event_day < dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date():
            continue
        # Require a Brunei locality or an explicit national reference in the actual article.
        if not re.search(r"Negara Brunei Darussalam|Brunei Darussalam|Bandar Seri Begawan|Temburong|Tutong|Kuala Belait|Belait|Berakas|Gadong|Katok|Pulaie", article_text, re.I):
            continue
        stable_id = hashlib.sha256((title.lower() + "|" + event_date + "|" + article_url).encode("utf-8")).hexdigest()[:16]
        events["mora-rss-" + stable_id] = {
            "id": "mora-rss-" + stable_id, "contentType": "event", "published": True,
            "title": title[:220], "eventDate": event_date, "venue": "",
            "organiser": "Kementerian Hal Ehwal Ugama / Pusat Da'wah Islamiah",
            "sourceName": "MORA / KHEU — official news feed", "sourceUrl": article_url,
            "description": article_text[:360], "sourceTier": "official-mora-rss",
            "verificationStatus": "official-announcement", "collectedAt": dt.datetime.now(dt.timezone.utc).isoformat()
        }
except Exception as exc:
    print("MORA official news RSS unavailable:", str(exc)[:160])

print("MORA RSS diagnostics:", json.dumps({"feedRead": mora_rss_read, "articlePagesRead": mora_rss_articles_read}))

# SharePoint's listing page can reject automated requests even when individual
# public announcements remain readable. Fall back to recent, known item IDs.
if "seen_mora_urls" not in locals():
    seen_mora_urls = set()
for item_id in range(5098, 5103):
    article_url = "https://www.mora.gov.bn/SitePages/Pengumuman.aspx?itemid=" + str(item_id)
    if article_url in seen_mora_urls:
        continue
    try:
        article_html = fetch(article_url).decode("utf-8", errors="replace")
    except Exception as exc:
        print("MORA item unavailable:", item_id, str(exc)[:100])
        continue
    article_text = unescape(re.sub(r"<[^>]+>", " ", article_html))
    article_text = re.sub(r"\s+", " ", article_text).strip()
    title_match = re.search(r"<meta[^>]+(?:property|name)=[\"'](?:og:title|title)[\"'][^>]+content=[\"']([^\"']+)", article_html, re.I)
    if not title_match:
        title_match = re.search(r"<title[^>]*>(.*?)</title>", article_html, re.I | re.S)
    title = unescape(re.sub(r"<[^>]+>", " ", title_match.group(1))).strip() if title_match else ""
    if not title:
        title = "MORA announcement " + str(item_id)
    if not TERMS.search(title + " " + article_text[:1200]):
        continue
    event_date = parse_event_date(article_text[:9000])
    if not event_date:
        continue
    event_id = "mora-" + str(item_id)
    if item_id == 5100:
        event_id = "mora-malam-munajat-258"
    elif item_id == 5102:
        event_id = "mora-belia-masjid-prihatin-20261206"
    events[event_id] = {
        "id": event_id, "contentType": "event", "published": True,
        "title": title[:220], "eventDate": event_date,
        "venue": "", "organiser": "Kementerian Hal Ehwal Ugama / Pusat Da'wah Islamiah",
        "sourceName": "MORA / KHEU", "sourceUrl": article_url,
        "description": article_text[:360],
        "sourceTier": "official-mora-announcement",
        "verificationStatus": "official-announcement",
        "collectedAt": dt.datetime.now(dt.timezone.utc).isoformat()
    }

for query in QUERIES:
    rss = "https://news.google.com/rss/search?q=" + urllib.parse.quote(query) + "&hl=ms&gl=BN&ceid=BN:ms"
    try:
        root = ET.fromstring(fetch(rss))
    except Exception as exc:
        print("Feed unavailable:", query, str(exc))
        continue
    for item in root.findall(".//item"):
        title = unescape(item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = unescape(item.findtext("description") or "").strip()
        combined = title + " " + desc
        if not link or not TERMS.search(combined):
            continue
        try:
            req = urllib.request.Request(link, headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as res:
                final_url = res.geturl()
        except Exception:
            final_url = link
        host = (urllib.parse.urlparse(final_url).hostname or "").lower()
        # Automated ingestion is limited to official Brunei government domains for this first release.
        if not (host == "gov.bn" or host.endswith(".gov.bn") or host.endswith(".edu.bn")):
            continue
        event_date = parse_event_date(combined + ' ' + urllib.parse.unquote(link))
        if not event_date:
            # Require an explicit event date in the announcement title/summary or event-date URL field; never use the RSS publication timestamp.
            continue
        key = (title.lower(), event_date, final_url)
        stable_id = hashlib.sha256("|".join(key).encode("utf-8")).hexdigest()[:16]
        events["|".join(key)] = {
            "id": "web-" + stable_id,
            "contentType": "event", "published": True,
            "title": title[:220], "eventDate": event_date,
            "venue": "", "organiser": "Brunei official government / education source",
            "sourceName": host, "sourceUrl": final_url,
            "description": re.sub(r"\s+", " ", desc)[:320],
            "sourceTier": "official-government", "collectedAt": dt.datetime.now(dt.timezone.utc).isoformat()
        }

# Remove completed programmes from the active Upcoming/Current feed.
today_local = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
active_events = {}
expired_removed = 0
for event in events.values():
    if event_is_expired(event):
        expired_removed += 1
        continue
    try:
        last_day = dt.date.fromisoformat(event.get("endDate") or event.get("eventDate") or "")
    except ValueError:
        try: last_day = dt.date.fromisoformat(event.get("eventDate") or "")
        except ValueError:
            continue
    if last_day < today_local:
        expired_removed += 1
        continue
    active_events[event.get("id") or str(len(active_events))] = event
events = active_events
print("Removed", expired_removed, "completed official event(s) from active feed")

# Publication safety gate: a date and an official publisher are not enough.
# Every public event must also identify a concrete Brunei venue. MORA article
# reports and search snippets often describe completed programmes without an
# upcoming venue; retain those as unverified candidates instead of publishing.
missing_venue_candidates = 0
for event in events.values():
    venue = re.sub(r"\\s+", " ", str(event.get("venue") or "")).strip()
    if not venue:
        event["published"] = False
        event["verificationStatus"] = "unverified-missing-venue"
        missing_venue_candidates += 1
print("Retained", missing_venue_candidates, "dated record(s) as unpublished candidates because venue is missing")

# Canonical de-duplication protects the feed when a search result and a
# first-party seed refer to the same event through slightly different URLs.
deduplicated = {}
for event in events.values():
    canonical = (re.sub(r"\s+", " ", event.get("title", "")).strip().lower(),
                 event.get("eventDate", ""),
                 urllib.parse.urlsplit(event.get("sourceUrl", "")).path.rstrip("/").lower())
    if canonical not in deduplicated or event.get("verificationStatus") == "official":
        deduplicated[canonical] = event

payload = {
    "schemaVersion": 1,
    "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
    "collector": "MIMBAR official-source event collector",
    "events": sorted(deduplicated.values(), key=lambda x: (x["eventDate"], x["title"])),
    "note": "Only announcements with an explicit event date from a Brunei government domain are included. Social channels are checked separately; anonymous access varies by platform."
}
OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Wrote", len(payload["events"]), "dated official event(s)")

# Keep official announcements that confirm a future programme but do not yet
# publish its exact Gregorian date or venue in a separate review queue. These
# records are never merged into events.json or the app's confirmed feed.
candidate_payload = {
    "schemaVersion": 1,
    "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
    "collector": "MIMBAR official-source unverified event candidate collector",
    "candidates": [
        {
            "id": "kheu-musahaf-final-1448-january-2027",
            "contentType": "event-candidate",
            "published": False,
            "title": "Musabaqah Menghafaz Al-Quran Berserta Pemahamannya Peringkat Akhir Kebangsaan Tahun 1448 Hijrah",
            "dateText": "January 2027 (exact Gregorian date not announced)",
            "eventDate": None,
            "time": None,
            "venue": None,
            "speaker": None,
            "organiser": "Kementerian Hal Ehwal Ugama / Pusat Pengajian dan Penyebaran Al-Quran MABIMS",
            "sourceName": "KHEU — official announcement",
            "sourceUrl": "https://www.kheu.gov.bn/SitePages/Pengumuman.aspx?itemid=5087",
            "sourceType": "official-institutional-announcement",
            "verificationStatus": "unverified-missing-exact-date-and-venue",
            "reason": "The 26 November 2026 announcement confirms the national final will be held in January 2027 but does not provide an exact date, time or final venue. Do not publish until a later official notice supplies these details."
        }
    ]
}
CANDIDATES_OUT.write_text(json.dumps(candidate_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Wrote", len(candidate_payload["candidates"]), "unverified official event candidate(s)")
