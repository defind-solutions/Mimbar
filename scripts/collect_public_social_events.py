#!/usr/bin/env python3
"""Discover explicitly dated Brunei Islamic events from public, search-indexed social posts.
Uses public search RSS only; never logs in, bypasses access controls, or treats a post date as an event date.
"""
import datetime as dt
import hashlib
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public-social-events.json"
REGISTRY = ROOT / "data" / "social-source-registry.json"
TODAY = dt.datetime.now(dt.timezone.utc).date()
TERMS = re.compile(r"ceramah|tazkirah|kuliah|majlis ilmu|munajat|masjid|surau|balai ibadat|forum perdana|pengajian|daurah|kuliah maghrib|kuliah subuh|majlis|program belia", re.I)
MONTHS = {"januari":1,"january":1,"februari":2,"february":2,"mac":3,"march":3,"april":4,"mei":5,"may":5,"jun":6,"june":6,"julai":7,"july":7,"ogos":8,"august":8,"september":9,"oktober":10,"october":10,"november":11,"disember":12,"december":12}
PATS = [
    re.compile(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b"),
    re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b"),
    re.compile(r"\b(\d{1,2})\s+(Januari|January|Februari|February|Mac|March|April|Mei|May|Jun|June|Julai|July|Ogos|August|September|Oktober|October|November|Disember|December)\s+(20\d{2})\b", re.I),
]
def event_date(text):
    text = unescape(re.sub(r"<[^>]+>", " ", text or ""))
    for pattern in PATS:
        for match in pattern.finditer(text):
            try:
                if pattern is PATS[0]:
                    year, month, day = map(int, match.groups())
                elif pattern is PATS[1]:
                    day, month, year = map(int, match.groups())
                else:
                    day, month_name, year = match.groups()
                    day, year, month = int(day), int(year), MONTHS[month_name.lower()]
                value = dt.date(year, month, day)
                if TODAY <= value <= TODAY + dt.timedelta(days=180):
                    return value.isoformat()
            except (ValueError, KeyError):
                continue
    return None

def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0 (compatible; MIMBAR public event discovery)"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read()

registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
handles = [item["username"] for item in registry.get("sources", []) if item.get("username")]
handle_query = " OR ".join("site:instagram.com/" + handle for handle in handles)
queries = [
    'site:instagram.com (Brunei OR "Brunei Darussalam") (masjid OR surau OR "belia masjid") (ceramah OR tazkirah OR kuliah OR munajat OR majlis)',
    'site:facebook.com (Brunei OR "Brunei Darussalam") (masjid OR surau OR "belia masjid") (ceramah OR tazkirah OR kuliah OR munajat OR majlis)',
    'site:t.me/s/ (Brunei OR "Brunei Darussalam") (masjid OR surau OR ceramah OR tazkirah OR kuliah OR munajat)',
    'site:tiktok.com (Brunei OR "Brunei Darussalam") (masjid OR ceramah OR tazkirah OR kuliah)',
    'site:youtube.com (Brunei OR "Brunei Darussalam") (masjid OR ceramah OR tazkirah OR kuliah OR majlis ilmu)',
    'site:x.com OR site:twitter.com Brunei (masjid OR ceramah OR tazkirah OR kuliah OR munajat)',
    (handle_query + ' (ceramah OR tazkirah OR kuliah OR munajat OR majlis) Brunei') if handle_query else "",
    'site:instagram.com/pdi_kheu OR site:facebook.com/pdi_kheu OR site:tiktok.com/@pdi_kheu (ceramah OR tazkirah OR kuliah OR munajat) Brunei',
]
queries = [query for query in queries if query]
allowed_hosts = ("instagram.com", "facebook.com", "t.me", "tiktok.com", "youtube.com", "youtu.be", "x.com", "twitter.com")
found = {}
engines = [
    ("Google News", "https://news.google.com/rss/search?q={query}&hl=ms&gl=BN&ceid=BN:ms"),
    ("Bing News", "https://www.bing.com/news/search?q={query}&format=rss"),
]
for query in queries:
    for engine_name, template in engines:
        rss_url = template.format(query=urllib.parse.quote(query))
        try:
            root = ET.fromstring(fetch(rss_url))
        except Exception as exc:
            print(engine_name, "feed unavailable:", str(exc))
            continue
        for item in root.findall(".//item"):
            title = unescape(item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            description = unescape(item.findtext("description") or "").strip()
            combined = title + " " + description
            if not link or not TERMS.search(combined):
                continue
            try:
                request = urllib.request.Request(link, headers={"User-Agent":"Mozilla/5.0"})
                with urllib.request.urlopen(request, timeout=12) as response:
                    final_url = response.geturl()
            except Exception:
                final_url = link
            host = (urllib.parse.urlparse(final_url).hostname or "").lower()
            if not any(host == allowed or host.endswith("." + allowed) for allowed in allowed_hosts):
                continue
            date = event_date(combined)
            if not date:
                continue
            key = (title.lower(), date, final_url)
            identity = hashlib.sha256("|".join(key).encode("utf-8")).hexdigest()[:16]
            platform = next((name for domain, name in [("instagram.com","Instagram"),("facebook.com","Facebook"),("t.me","Telegram"),("tiktok.com","TikTok"),("youtube.com","YouTube"),("youtu.be","YouTube"),("x.com","X"),("twitter.com","X")] if host == domain or host.endswith("." + domain)), engine_name)
            found["|".join(key)] = {
                "id":"public-social-" + identity, "contentType":"event", "published":True,
                "title":title[:220], "eventDate":date, "venue":"",
                "organiser":"Public social announcement — verify with organiser",
                "sourceName":platform, "sourceUrl":final_url,
                "description":re.sub(r"\s+", " ", description)[:360],
                "sourceTier":"public-social-indexed", "verificationStatus":"needs-confirmation",
                "collectedAt":dt.datetime.now(dt.timezone.utc).isoformat()
            }

payload = {
    "schemaVersion":1, "generatedAt":dt.datetime.now(dt.timezone.utc).isoformat(),
    "collector":"MIMBAR public social search-index discovery",
    "events":sorted(found.values(), key=lambda event:(event["eventDate"], event["title"])),
    "status":"active",
    "note":"Search-indexed public Instagram, Facebook, Telegram, TikTok, YouTube and X posts only. Not exhaustive. Explicit future event date required; confirm details with organiser."
}
OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Wrote", len(payload["events"]), "dated public social event(s)")
