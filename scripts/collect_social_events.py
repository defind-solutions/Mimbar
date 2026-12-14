#!/usr/bin/env python3
"""Collect explicitly dated mosque/community event posts through Meta's Instagram Graph API Business Discovery.

Requires META_IG_ACCESS_TOKEN and META_IG_USER_ID GitHub Actions secrets.
The token-owning Instagram professional account must be connected to a Facebook Page,
and Meta must grant the required Instagram Graph API permissions/features. This does
not scrape Instagram webpages or bypass access controls.
"""
import datetime as dt
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = json.loads((ROOT / "data/social-source-registry.json").read_text(encoding="utf-8"))
OUT = ROOT / "social-events.json"
API_VERSION = "v27.0"
TOKEN = os.getenv("META_IG_ACCESS_TOKEN", "").strip()
IG_USER_ID = os.getenv("META_IG_USER_ID", "").strip()
EVENT_TERMS = re.compile(r"ceramah|tazkirah|kuliah|majlis ilmu|munajat|masjid|surau|forum|kuliah maghrib|kuliah subuh|iftar|berbuka|qiamullail", re.I)
MONTHS = {"januari":1,"january":1,"februari":2,"february":2,"mac":3,"march":3,"april":4,"mei":5,"may":5,"jun":6,"june":6,"julai":7,"july":7,"ogos":8,"august":8,"september":9,"oktober":10,"october":10,"november":11,"disember":12,"december":12}
DATE_PATTERNS = [
    re.compile(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b"),
    re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b"),
    re.compile(r"\b(\d{1,2})\s+(Januari|January|Februari|February|Mac|March|April|Mei|May|Jun|June|Julai|July|Ogos|August|September|Oktober|October|November|Disember|December)\s+(20\d{2})\b", re.I),
]
def parse_date(text):
    for pattern in DATE_PATTERNS:
        for match in pattern.finditer(text or ""):
            try:
                if pattern is DATE_PATTERNS[0]:
                    year, month, day = map(int, match.groups())
                elif pattern is DATE_PATTERNS[1]:
                    day, month, year = map(int, match.groups())
                else:
                    day, month_name, year = match.groups()
                    day, year, month = int(day), int(year), MONTHS[month_name.lower()]
                value = dt.date(year, month, day)
                if 2025 <= year <= 2032:
                    return value.isoformat()
            except (ValueError, KeyError):
                pass
    return None

def graph_get(path, params):
    params["access_token"] = TOKEN
    url = f"https://graph.facebook.com/{API_VERSION}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent":"MIMBAR-Brunei-Community-Events/1.0"})
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))

def main():
    if not TOKEN or not IG_USER_ID:
        missing = [name for name, value in (("META_IG_ACCESS_TOKEN", TOKEN), ("META_IG_USER_ID", IG_USER_ID)) if not value]
        checked_at = dt.datetime.now(dt.timezone.utc).isoformat()
        source_status = [
            {"sourceId": source.get("id"), "platform": source.get("platform"),
             "username": source.get("username"), "url": source.get("url"),
             "status": "blocked_missing_meta_credentials",
             "missingCredentials": missing}
            for source in REGISTRY.get("sources", []) if source.get("platform") == "instagram"
        ]
        payload = {
            "schemaVersion": 1, "generatedAt": checked_at,
            "collector": "MIMBAR authorised Meta Instagram Business Discovery",
            "events": [], "status": "awaiting_meta_credentials",
            "diagnostics": {"instagramSourcesConfigured": len(source_status),
                            "instagramProfilesRead": 0, "postsRead": 0,
                            "eventsFound": 0, "blockedOrUnavailable": len(source_status),
                            "missingCredentials": missing},
            "sourceChecks": source_status,
            "note": "No Instagram accounts were queried. Configure the missing GitHub Actions secrets and grant the token-owning professional Instagram account the required Meta Business Discovery access. A successful workflow exit does not mean Instagram posts were collected."
        }
        OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        print("Social collector blocked:", json.dumps(payload["diagnostics"]))
        return
    events = {}
    for source in REGISTRY["sources"]:
        if source["platform"] != "instagram":
            continue
        username = source["username"]
        try:
            data = graph_get(IG_USER_ID, {"fields":f"business_discovery.username({username}){{username,media.limit(30){{id,caption,permalink,timestamp,media_type}}}}"})
            profile = data.get("business_discovery") or {}
            media = (profile.get("media") or {}).get("data") or []
        except Exception as exc:
            print(f"Could not read @{username}: {exc}")
            continue
        for post in media:
            caption = post.get("caption") or ""
            if not EVENT_TERMS.search(caption):
                continue
            event_date = parse_date(caption)
            if not event_date:
                continue
            # A post date is not an event date, and an Instagram profile is not
            # an original post URL. Keep dated captions as unverified candidates
            # until Brunei venue evidence and the individual permalink are present.
            event_day = dt.date.fromisoformat(event_date)
            brunei_today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
            if event_day < brunei_today:
                continue
            permalink = (post.get("permalink") or "").strip()
            if not permalink or permalink == source["url"]:
                continue
            title = next((line.strip(" •-\t") for line in caption.splitlines() if line.strip()), f"Event at @{username}")[:180]
            stable = hashlib.sha256(f"{source['id']}|{post.get('id')}|{event_date}".encode()).hexdigest()[:16]
            events[stable] = {
                "id":"social-"+stable,"contentType":"event","published":False,
                "title":title,"eventDate":event_date,"time":"",
                "venue":"","organiser":profile.get("username",username),
                "sourceName":"Instagram @"+username,"sourceUrl":permalink,
                "description":caption[:500],"sourceTier":"community-social",
                "verificationStatus":"unverified-needs-brunei-venue",
                "needsVerification":True,"verificationNote":"Explicit event date and original post URL found; venue must independently establish a Brunei location before publication."
            }
    payload = {
        "schemaVersion":1,"generatedAt":dt.datetime.now(dt.timezone.utc).isoformat(),
        "collector":"MIMBAR authorised Meta Instagram Business Discovery",
        "events":sorted(events.values(),key=lambda item:(item["eventDate"],item["title"])),
        "note":"Only captions with an explicit event date are included. Verify venue/time from original announcement before attending."
    }
    OUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Wrote {len(events)} dated social event candidate(s).")
if __name__ == "__main__":
    main()
