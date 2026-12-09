#!/usr/bin/env python3
"""Collect dated Brunei Islamic event announcements from indexed official sources.
Only explicit event dates are accepted; publication dates are never treated as event dates.
"""
import datetime as dt
import hashlib
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "events.json"
QUERIES = [
    'site:mora.gov.bn (ceramah OR tazkirah OR kuliah OR "Malam Munajat" OR masjid)',
    'site:kheu.gov.bn (ceramah OR tazkirah OR kuliah OR masjid OR "majlis ilmu")',
    'site:gov.bn Brunei masjid (ceramah OR tazkirah OR kuliah)',
    'site:ubd.edu.bn ("Quranic Journey" OR masjid OR tazkirah OR kuliah OR ceramah)',
    'site:unissa.edu.bn (ceramah OR tazkirah OR kuliah OR masjid OR Quran)',
    'site:kupu-sb.edu.bn (ceramah OR tazkirah OR kuliah OR masjid)',
    'site:pelitabrunei.gov.bn (ceramah OR tazkirah OR kuliah OR masjid)',
    'site:mufti.gov.bn (ceramah OR tazkirah OR kuliah OR majlis)'
]
TERMS = re.compile(r"ceramah|tazkirah|kuliah|majlis ilmu|munajat|masjid|surau|balai ibadat", re.I)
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

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent":"MIMBAR-Brunei-Events/1.1 (+https://defind-solutions.github.io/Mimbar/)"})
    with urllib.request.urlopen(req, timeout=20) as res:
        return res.read()

def page_text(raw):
    value = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
    value = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", value)
    value = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|article|section)>", "\n", value)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value))).strip()

def extract_event_time(text):
    match = re.search(r"\b(?:pukul|jam)\s*([01]?\d|2[0-3])(?:[:.]([0-5]\d))?\s*(pagi|petang|malam|am|pm)?\b", text or "", re.I)
    if not match: return "", "", ""
    hour=int(match.group(1)); minute=int(match.group(2) or 0); period=(match.group(3) or "").lower()
    if period in ("petang","malam","pm") and hour < 12: hour += 12
    if period in ("pagi","am") and hour == 12: hour = 0
    display=match.group(0).strip()
    return display, f"{hour:02d}:{minute:02d}", ""

def extract_event_venue(text):
    match=re.search(r"\b(?:bertempat\s+di|di|at)\s+((?:Masjid|Surau|Mushalla|Mushola|Balai Ibadat|Dewan|Auditorium|Universiti)\b[^.;,\n]{2,100})",text or "",re.I)
    return re.sub(r"\s+"," ",match.group(1)).strip() if match else ""

def event_date_from(text, title=""):
    # A date must be tied to event wording, or appear in the announcement headline.
    context = re.compile(r"(?:akan\s+)?(?:diadakan|berlangsung|dilaksanakan|dijalankan|bermula|pada|from|on)\s*(?:pada)?\s*((?:20\d{2}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[./-]\d{1,2}[./-]20\d{2}|\d{1,2}\s+(?:Januari|January|Februari|February|Mac|March|April|Mei|May|Jun|June|Julai|July|Ogos|August|September|Oktober|October|November|Disember|December)\s+20\d{2}))", re.I)
    for match in context.finditer(text or ""):
        found = parse_event_date(match.group(1))
        if found: return found
    for match in DATE_PATTERNS[0].finditer(title or ""):
        found = parse_event_date(match.group(0))
        if found: return found
    for match in DATE_PATTERNS[1].finditer(title or ""):
        found = parse_event_date(match.group(0))
        if found: return found
    for match in DATE_PATTERNS[2].finditer(title or ""):
        found = parse_event_date(match.group(0))
        if found: return found
    return None

events = {}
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
        summary = page_text(desc)
        combined = title + " " + summary
        if not link or not TERMS.search(combined):
            continue
        try:
            req = urllib.request.Request(link, headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as res:
                final_url = res.geturl()
                page_html = res.read()
        except Exception:
            final_url = link
            page_html = b""
        host = (urllib.parse.urlparse(final_url).hostname or "").lower()
        # Only official Brunei government and education domains are auto-published.
        if not (host == "gov.bn" or host.endswith(".gov.bn") or host.endswith(".edu.bn")):
            continue
        article_text = page_text(page_html)
        event_date = event_date_from(title + " " + summary + " " + article_text[:12000], title)
        if not event_date:
            # Never substitute an article publication date for an event date.
            continue
        event_time, start_time, _ = extract_event_time(article_text)
        venue = extract_event_venue(article_text)
        key = (title.lower(), event_date, final_url)
        stable_id = hashlib.sha256("|".join(key).encode("utf-8")).hexdigest()[:16]
        events["|".join(key)] = {
            "id": "web-" + stable_id,
            "contentType": "event", "published": True,
            "title": title[:220], "eventDate": event_date,
            "venue": venue, "time": event_time, "startTime": start_time,
            "organiser": "Brunei official government / education source",
            "sourceName": host, "sourceUrl": final_url,
            "description": re.sub(r"\s+", " ", summary + " " + article_text[:300])[:320],
            "sourceTier": "official-government", "collectedAt": dt.datetime.now(dt.timezone.utc).isoformat()
        }

payload = {
    "schemaVersion": 1,
    "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
    "collector": "MIMBAR official-source event collector",
    "events": sorted(events.values(), key=lambda x: (x["eventDate"], x["title"])),
    "sources": ["MORA", "KHEU", "Jabatan Mufti", "UNISSA", "UBD", "KUPU SB", "Pelita Brunei", "other Brunei .gov.bn and .edu.bn domains"],
    "note": "Only explicit event dates tied to event wording or an announcement headline are accepted. Article publication dates are never substituted. Public mosque social profiles remain link-only until authorised feeds or confirmed account connections are available."
}
OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Wrote", len(payload["events"]), "dated official event(s)")
