#!/usr/bin/env python3
"""MIMBAR public social discovery for Brunei mosque/community events.

No account following, likes, comments, messaging, login, cookies, or access-control bypass.
Discovers public profile/post URLs through public search indexes, then reads publicly
accessible pages. Platforms may limit anonymous access; inaccessible sources are reported.
"""
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
import hashlib
import html
import json
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public-social-events.json"
REGISTRY = ROOT / "data" / "mosque-source-registry.json"
SOCIAL_REGISTRY = ROOT / "data" / "social-source-registry.json"
INDIVIDUAL_SOCIAL_REGISTRY = ROOT / "data" / "individual-mosque-social-registry.json"
TODAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()  # Brunei-local event date
MAX_PAGES = 60  # Bound Telegram history scans so scheduled collection completes reliably.
MAX_PROFILE_PAGES = 80
TERMS = re.compile(r"ceramah|tazkirah|kuliah|majlis ilmu|munajat|masjid|surau|balai ibadat|forum perdana|pengajian|daurah|kuliah maghrib|kuliah subuh|program belia|belia masjid|kuliah dhuha|kuliah zohor", re.I)
EVENT_CUE = re.compile(r"📅|📆|🗓️|akan\s+(?:diadakan|berlangsung|dijalankan)|tarikh|masa|tempat|bermula|berlangsung|hingga|sehingga|sampai|pukul|jam|\bpada\b|\b(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)\b|\b(?:pagi|petang|malam|tengah\s+hari|subuh|zohor|asar|maghrib|isyak|am|pm)\b|from|until|between|held|date|time", re.I)
MONTHS = {"jan":1,"januari":1,"january":1,"feb":2,"februari":2,"febuari":2,"february":2,"mac":3,"mar":3,"march":3,"apr":4,"april":4,"mei":5,"may":5,"jun":6,"june":6,"julai":7,"july":7,"ogos":8,"aug":8,"august":8,"sep":9,"september":9,"okt":10,"oktober":10,"oct":10,"october":10,"nov":11,"november":11,"disember":12,"dec":12,"dis":12,"december":12}
DATE_RE = re.compile(r"\b(?:((?:20\d{2})[-/](?:\d{1,2})[-/](?:\d{1,2}))|(\d{1,2}[./-]\d{1,2}[./-]20\d{2})|((?:\d{1,2})\s*(?:(?:st|nd|rd|th|hb\.?)\s*)?(?:Jan|Januari|January|Feb|Februari|Febuari|February|Mac|Mar|March|Apr|April|Mei|May|Jun|June|Julai|July|Ogos|Aug|August|Sep|September|Okt|Oktober|Oct|October|Nov|November|Dis|Disember|Dec|December)(?:\s+(20\d{2})M?)?)|(\d{1,2}[./-]\d{1,2}(?![./-]\d{2,4})))\b", re.I)
ALLOWED = ("instagram.com","facebook.com","t.me","telegram.me","tiktok.com","youtube.com","youtu.be","x.com","twitter.com","whatsapp.com","linktr.ee","mora.gov.bn","kheu.gov.bn")
# Explicit foreign geography overrides a trusted channel's Brunei provenance.
# Brunei channels can repost Malaysian/Singaporean announcements; channel identity
# alone must never convert a clearly foreign venue into a Brunei event.
FOREIGN_EVENT_PLACE = re.compile(
    r"\b(?:Malaysia|Malaysian|Selangor|Kuala Lumpur|Putrajaya|Johor|Kedah|Kelantan|"
    r"Terengganu|Perak|Pulau Pinang|Penang|Pahang|Perlis|Melaka|Negeri Sembilan|"
    r"Sabah|Sarawak|Labuan|Taiping|Kota Kinabalu|Shah Alam|Petaling Jaya|"
    r"Singapore|Singapura|Indonesia|Jakarta|Bandung|Surabaya)\b", re.I
)
# A foreign place is disqualifying only when it belongs to the venue field.
# Telegram captions are flattened during extraction, so checking an entire caption
# for both a venue word and a country name falsely rejects Brunei events featuring
# overseas speakers. Restrict the check to explicitly labelled venue segments.
VENUE_SEGMENT_RE = re.compile(
    r"(?:📍\s*|(?:tempat|lokasi|venue|location|bertempat(?:\s+di)?)\s*[:：-]\s*)"
    r"([^.!?\n]{1,180})",
    re.I
)
VENUE_STOP_RE = re.compile(
    r"\s+(?:bersama|penceramah|speaker|tetamu kehormat|anjuran|disampaikan oleh)\s*[:：-]",
    re.I
)

def has_foreign_venue(text):
    """Reject explicit foreign locations in a labelled venue segment only."""
    for match in VENUE_SEGMENT_RE.finditer(text or ""):
        segment = VENUE_STOP_RE.split(match.group(1), maxsplit=1)[0]
        if FOREIGN_EVENT_PLACE.search(segment):
            return True
    return False

def extract_brunei_venue(text, brunei_places, mosque_patterns):
    """Return a labelled venue only when that venue itself proves Brunei locality."""
    for match in VENUE_SEGMENT_RE.finditer(text or ""):
        venue = VENUE_STOP_RE.split(match.group(1), maxsplit=1)[0].strip(" \t,;|:")
        if not venue or FOREIGN_EVENT_PLACE.search(venue):
            continue
        if brunei_places.search(venue) or any(rx.search(venue) for rx in mosque_patterns):
            return venue[:220]
    return ""


PLATFORMS = [("instagram.com","Instagram"),("facebook.com","Facebook"),("t.me","Telegram"),("telegram.me","Telegram"),("tiktok.com","TikTok"),("youtube.com","YouTube"),("youtu.be","YouTube"),("x.com","X"),("twitter.com","X"),("whatsapp.com","WhatsApp")]

class SearchParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]; self.all_links=[]; self.current=None; self.in_snippet=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="a" and a.get("href"):self.all_links.append({"url":a.get("href",""),"title":""})
        if tag=="a" and ("result__a" in a.get("class","") or "result-link" in a.get("class","")):
            self.current={"url":a.get("href",""),"title":""}
            self.links.append(self.current)
        if tag in ("a","div","td") and ("result__snippet" in a.get("class","") or "result-snippet" in a.get("class","")):
            self.in_snippet=True
    def handle_data(self,data):
        if self.current is not None: self.current["title"]+=data
        elif self.in_snippet and self.links: self.links[-1]["snippet"]=(self.links[-1].get("snippet","")+" "+data).strip()
    def handle_endtag(self,tag):
        if tag=="a": self.current=None
        if tag in ("div","td"): self.in_snippet=False

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.meta=[]; self.links=[]; self.skip_depth=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("script","style","noscript"):
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if tag=="meta":
            key=(a.get("property") or a.get("name") or "").lower()
            if key in ("og:description","description","og:title","twitter:description","twitter:title","og:site_name"):
                self.meta.append(a.get("content",""))
        if tag=="a" and a.get("href"): self.links.append(a["href"])
    def handle_endtag(self,tag):
        if tag in ("script","style","noscript") and self.skip_depth:
            self.skip_depth -= 1
    def handle_data(self,data):
        if not self.skip_depth and data.strip(): self.parts.append(data.strip())


class TelegramParser(HTMLParser):
    """Extract each Telegram preview message without ending at nested layout divs."""
    def __init__(self):
        super().__init__()
        self.messages=[]
        self.current=None
        self.wrapper_depth=0
        self.text_depth=None

    def _finish_message(self):
        if not self.current:
            return
        text_value=re.sub(r"\s+"," "," ".join(self.current["text_parts"])).strip()
        if text_value or self.current.get("photo_urls"):
            self.current["text"]=html.unescape(text_value)
            self.current["photo_urls"]=list(dict.fromkeys(self.current.get("photo_urls", [])))
            self.messages.append(self.current)
        self.current=None
        self.wrapper_depth=0
        self.text_depth=None

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        cls=a.get("class","")
        if tag=="div" and "tgme_widget_message_wrap" in cls:
            if self.current:
                self._finish_message()
            self.current={"text_parts":[],"post_url":"","data_post":a.get("data-post",""),"photo_urls":[],"posted_at":""}
            self.wrapper_depth=1
            self.text_depth=None
            return
        if self.current is None:
            return
        # Telegram exposes the original message publication timestamp in a nested
        # <time datetime="..."> element. Retain it only as context for resolving
        # explicit relative phrases such as "malam ini" or "esok".
        if tag == "time" and a.get("datetime") and not self.current.get("posted_at"):
            self.current["posted_at"] = a.get("datetime", "").strip()
        # Public Telegram poster media appears as img src/data-src/srcset or a
        # CSS background on the photo wrapper. Restrict extraction to Telegram CDNs.
        # Parse each media attribute according to its own syntax. In particular,
        # srcset entries contain density descriptors ("1x", "2x") after the URL;
        # treating the whole token as a URL appends that descriptor to signed CDN
        # URLs and can provoke HTTP 400 responses from Telegram's media host.
        media_candidates = [a.get("src", ""), a.get("data-src", "")]
        for entry in (a.get("srcset", "") or "").split(","):
            parts = entry.strip().split()
            if parts:
                media_candidates.append(parts[0])
        for css_url in re.findall(r"url\(\s*['\"]?(https?://[^'\")]+)", a.get("style", ""), re.I):
            media_candidates.append(css_url.strip())
        for candidate in media_candidates:
            candidate = html.unescape((candidate or "").strip().strip("\"'(),;"))
            parsed = urllib.parse.urlparse(candidate)
            host = (parsed.hostname or "").lower()
            if parsed.scheme not in ("http", "https"):
                continue
            if re.fullmatch(r"cdn\d+\.telesco\.pe", host) or host.endswith(".telegram.org"):
                if candidate not in self.current["photo_urls"]:
                    self.current["photo_urls"].append(candidate)
        if tag=="div":
            # Telegram puts data-post on the nested .tgme_widget_message div,
            # not consistently on the outer *_wrap container. Capture it here
            # so the exclusive ?before=<oldest-id> cursor can advance.
            nested_post=a.get("data-post","").strip()
            if nested_post and not self.current.get("data_post"):
                self.current["data_post"]=nested_post
            self.wrapper_depth+=1
            if "tgme_widget_message_text" in cls:
                self.text_depth=self.wrapper_depth
        if tag=="a":
            href=a.get("href","")
            if re.search(r"(?:https?://t\.me)?/[^\s\"']+/\d+(?:\?[^\s\"']*)?$",href,re.I):
                if href.startswith("/"):
                    href="https://t.me"+href
                self.current["post_url"]=href

    def handle_data(self,data):
        if self.current is not None and self.text_depth is not None and data.strip():
            self.current["text_parts"].append(data.strip())

    def handle_endtag(self,tag):
        if self.current is None or tag!="div":
            return
        if self.text_depth==self.wrapper_depth:
            self.text_depth=None
        self.wrapper_depth-=1
        if self.wrapper_depth<=0:
            self._finish_message()

    def close(self):
        super().close()
        if self.current:
            self._finish_message()

def fetch(url,timeout=12):
    req=urllib.request.Request(url,headers={
        "User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        "Accept":"text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language":"ms,en;q=0.9"
    })
    with urllib.request.urlopen(req,timeout=timeout) as res:
        return res.geturl(),res.read()

def host_ok(url):
    host=(urllib.parse.urlparse(url).hostname or "").lower()
    return any(host==d or host.endswith("."+d) for d in ALLOWED)

def is_login_gated_redirect(requested_url, final_url):
    """Return true when a public profile/post fetch lands on a platform login wall."""
    parsed = urllib.parse.urlparse(final_url or "")
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()
    if host.endswith("instagram.com") and path.startswith(("/accounts/login", "/login")):
        return True
    if host.endswith("facebook.com") and path.startswith(("/login", "/checkpoint")):
        return True
    if host.endswith(("x.com", "twitter.com")) and path.startswith("/i/flow/login"):
        return True
    return False

def platform(url):
    host=(urllib.parse.urlparse(url).hostname or "").lower()
    return next((name for domain,name in PLATFORMS if host==domain or host.endswith("."+domain)),"Public web")


def social_source_url(source):
    """Prefer the exact URL verified by an organisation over reconstructing a handle URL."""
    direct = (source.get("url") or "").strip()
    if direct and host_ok(direct):
        return direct
    username = (source.get("username") or "").strip()
    source_platform = (source.get("platform") or "").lower()
    if not username:
        return ""
    if source_platform == "instagram":
        url = f"https://www.instagram.com/{username}/"
    elif source_platform == "facebook":
        url = f"https://www.facebook.com/{username}/"
    elif source_platform == "tiktok":
        url = f"https://www.tiktok.com/@{username}"
    elif source_platform in ("x", "twitter"):
        url = f"https://x.com/{username}"
    elif source_platform == "telegram":
        url = f"https://t.me/s/{username}"
    elif source_platform == "youtube":
        url = f"https://www.youtube.com/@{username}"
    else:
        return ""
    return url if host_ok(url) else ""


def canonical_candidate_url(url):
    """Drop tracking parameters but preserve query IDs required for real post permalinks.

    YouTube watch URLs need `v`; Facebook photo/story URLs need `fbid` or
    `story_fbid`. Stripping every query parameter silently turns those real
    posts into generic profile-like URLs and prevents their content being read.
    """
    parsed = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)
    identity = {
        key: values[0]
        for key, values in query.items()
        if key in ("v", "fbid", "story_fbid") and values and values[0]
    }
    # Facebook page/profile.php links use a numeric id as the account identity.
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host.endswith("facebook.com") and parsed.path.lower().endswith("/profile.php"):
        if query.get("id") and query["id"][0]:
            identity["id"] = query["id"][0]
    return urllib.parse.urlunsplit((
        parsed.scheme, parsed.netloc, parsed.path,
        urllib.parse.urlencode(identity), ""
    ))


def is_event_post_url(url):
    """Reject generic profile/link-hub pages as event records; require a post/video URL."""
    parsed=urllib.parse.urlparse(url)
    host=(parsed.hostname or "").lower()
    path=parsed.path.lower()
    if host in ("mora.gov.bn","www.mora.gov.bn","kheu.gov.bn","www.kheu.gov.bn"):
        if path in ("/", "/ceramah-dan-kursus/", "/sitepages/pengumuman.aspx"):
            return bool(urllib.parse.parse_qs(parsed.query).get("itemid"))
        return len([part for part in path.split("/") if part]) >= 1
    if host.endswith("instagram.com"):
        return bool(re.search(r"/(?:p|reel|reels|tv)/[^/]+",path))
    if host.endswith("facebook.com"):
        return bool(re.search(r"/(?:posts|videos|photos|watch)/",path) or re.search(r"/permalink/\d+",path) or (path.endswith("/photo.php") and bool(urllib.parse.parse_qs(parsed.query).get("fbid"))) or (path.endswith("/story.php") and bool(urllib.parse.parse_qs(parsed.query).get("story_fbid"))))
    if host.endswith("tiktok.com"):
        return "/video/" in path
    if host.endswith(("x.com","twitter.com")):
        return "/status/" in path
    if host.endswith("youtube.com"):
        if path == "/watch":
            return bool(urllib.parse.parse_qs(parsed.query).get("v"))
        if path.startswith("/shorts/"):
            return len([part for part in path.split("/") if part]) >= 2
        return False
    if host.endswith("youtu.be"):
        return bool(path.strip("/"))
    return False

def page_text(raw):
    p=PageParser()
    try:p.feed(raw.decode("utf-8",errors="replace"))
    except Exception:pass
    text=html.unescape(" ".join(p.meta+p.parts))
    return re.sub(r"\s+"," ",text).strip(),p.links

# Latest collection read 518 of 600 OCR attempts successfully but left 5,357
# images beyond budget. Increase the bounded global budget by 50% and the
# per-channel allowance proportionally; pagination remains capped at 60 pages.
MAX_TELEGRAM_OCR_IMAGES = 900  # Expand recent event-poster coverage within a bounded run.
MAX_TELEGRAM_OCR_IMAGES_PER_CHANNEL = 135  # Preserve fair coverage across channels.
MAX_TELEGRAM_IMAGE_BYTES = 5 * 1024 * 1024


def telegram_ocr_batch_limit(global_remaining, channel_remaining, available):
    """Bound each OCR batch by global and per-channel budgets for fair coverage."""
    return max(0, min(3, int(global_remaining), int(channel_remaining), int(available)))


def telegram_message_priority(message):
    """Prioritise likely event announcements before unrelated poster images.

    Telegram channels contain many photos unrelated to programmes. Sorting each
    channel's already-newest-first messages by caption evidence preserves recency
    within each class while reserving the bounded OCR budget for likely events
    and poster-only messages before unrelated image traffic.
    """
    text = re.sub(r"\s+", " ", message.get("text", "")).strip()
    has_terms = bool(TERMS.search(text))
    has_cue = bool(EVENT_CUE.search(text))
    has_photo = bool(message.get("photo_urls"))
    if has_terms and has_cue:
        return 0
    if has_terms:
        return 1
    if has_cue and has_photo:
        return 2
    if has_photo and not text:
        return 3
    if has_photo:
        return 4
    return 5

def should_ocr_telegram_message(message):
    """Spend poster OCR on event-like captions and image-only posts, not unrelated photos.

    A caption with no Islamic-event term and no date/time cue is weak evidence that
    its attached image is an event poster. Skipping those images preserves OCR
    capacity for likely announcements. Image-only posts remain eligible because
    the poster itself may contain all event details.
    """
    if not message.get("photo_urls"):
        return False
    text = re.sub(r"\s+", " ", message.get("text", "")).strip()
    return not text or bool(TERMS.search(text)) or bool(EVENT_CUE.search(text))

def build_telegram_image_request(url):
    """Build a browser-like but unauthenticated request for public Telegram CDN media."""
    return urllib.request.Request(url, headers={
        "User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Referer":"https://t.me/",
        "Accept":"image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        "Accept-Language":"ms,en;q=0.9",
    })


def ocr_telegram_images(urls, stats):
    """OCR a bounded sample of public Telegram posters; text remains untrusted."""
    if not urls or not shutil.which("tesseract"):
        return ""
    chunks = []
    for url in urls[:3]:
        stats["telegramPosterOcrAttempts"] += 1
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        if not (re.fullmatch(r"cdn\d+\.telesco\.pe", host) or host.endswith(".telegram.org")):
            continue
        path = ""
        try:
            # Telegram's media CDN can reject bare urllib requests with HTTP 400.
            # Keep the original signed URL intact and use public-page request headers.
            request = build_telegram_image_request(url)
            with urllib.request.urlopen(request, timeout=10) as response:
                content_type = (response.headers.get("Content-Type") or "").lower()
                if not content_type.startswith("image/"):
                    continue
                data = response.read(MAX_TELEGRAM_IMAGE_BYTES + 1)
            if not data or len(data) > MAX_TELEGRAM_IMAGE_BYTES:
                continue
            suffix = ".png" if "png" in content_type else ".jpg"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as image_file:
                image_file.write(data)
                path = image_file.name
            result = subprocess.run(
                ["tesseract", path, "stdout", "-l", "msa+eng", "--psm", "6"],
                capture_output=True, text=True, timeout=15, check=False
            )
            if result.returncode == 0 and result.stdout.strip():
                chunks.append(result.stdout.strip())
                stats["telegramPosterOcrImagesRead"] += 1
        except Exception as exc:
            stats["telegramPosterOcrErrors"] += 1
            if stats["telegramPosterOcrErrors"] <= 12:
                # Telegram CDN 400 responses need their response body to distinguish
                # malformed/expired media URLs from CDN-side request rejection.
                # Log only the CDN host and a short body excerpt; never log the
                # signed media URL or its query parameters.
                status = getattr(exc, "code", None)
                detail = ""
                if status:
                    try:
                        detail = re.sub(r"\s+", " ", exc.read(512).decode("utf-8", errors="replace")).strip()
                    except Exception:
                        detail = ""
                host_label = host or "unknown-host"
                diagnostic = detail[:180] if detail else str(exc)[:100]
                print(
                    "Telegram poster OCR unavailable:",
                    f"host={host_label} status={status or 'network'} detail={diagnostic}"
                )
        finally:
            if path:
                try: Path(path).unlink(missing_ok=True)
                except Exception: pass
    return re.sub(r"\s+", " ", " ".join(chunks)).strip()


def date_value(raw):
    raw=(raw or "").strip()
    try:
        if re.fullmatch(r"20\d{2}[-/]\d{1,2}[-/]\d{1,2}",raw):
            return dt.date.fromisoformat(raw.replace("/","-"))
        m=re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](20\d{2})",raw)
        if m:return dt.date(int(m.group(3)),int(m.group(2)),int(m.group(1)))
        m=re.fullmatch(r"(\d{1,2})\s*(?:(?:st|nd|rd|th|hb\.?)\s*)?([A-Za-z]+)(?:\s+(20\d{2})M?)?",raw,re.I)
        if m:
            day=int(m.group(1)); month=MONTHS[m.group(2).lower()]
            if m.group(3):
                return dt.date(int(m.group(3)),month,day)
            # Brunei event posters commonly omit the year. Infer only the nearest
            # upcoming occurrence; extract_dates still enforces the 180-day window.
            today=TODAY
            candidates=[]
            for year in (today.year,today.year+1):
                try:candidates.append(dt.date(year,month,day))
                except ValueError:pass
            future=[d for d in candidates if d>=today]
            return min(future) if future else max(candidates)
        # Brunei announcements commonly use day/month (DD/MM) without a year. English ordinal dates (e.g. 18th December 2026) are accepted above.
        # The surrounding event-cue and 180-day checks remain mandatory.
        m=re.fullmatch(r"(\d{1,2})[./-](\d{1,2})",raw)
        if m:
            day,month=map(int,m.groups())
            today=TODAY
            candidates=[]
            for year in (today.year,today.year+1):
                try:candidates.append(dt.date(year,month,day))
                except ValueError:pass
            future=[d for d in candidates if d>=today]
            return min(future) if future else (max(candidates) if candidates else None)
    except (ValueError,KeyError):pass
    return None


def extract_relative_event_date(text, posted_at, today=None):
    """Resolve an explicit relative event phrase against a recent Telegram post timestamp.

    This is intentionally narrow: only today/tonight/tomorrow phrases on posts
    published within the last two Brunei-local days are eligible. The result is
    still only a candidate until the normal Brunei venue and permalink checks pass.
    """
    value = html.unescape(text or "")
    if not re.search(r"\b(?:hari\s+ini|malam\s+ini|malam\s+ni|esok|besok)\b", value, re.I):
        return None
    try:
        published = dt.datetime.fromisoformat((posted_at or "").replace("Z", "+00:00"))
        if published.tzinfo is None:
            return None
        brunei_tz = dt.timezone(dt.timedelta(hours=8))
        published_local = published.astimezone(brunei_tz)
        reference_day = today or TODAY
        if published_local.date() < reference_day - dt.timedelta(days=2) or published_local.date() > reference_day:
            return None
        if re.search(r"\b(?:esok|besok)\b", value, re.I):
            result = published_local.date() + dt.timedelta(days=1)
        else:
            result = published_local.date()
        if result < reference_day or result > reference_day + dt.timedelta(days=2):
            return None
        return result
    except (TypeError, ValueError, OverflowError):
        return None


def has_only_past_explicit_gregorian_dates(text):
    """Reject stale posts, including explicit day ranges such as 16-17 Mac 2024."""
    value = text or ""
    explicit = []
    for match in DATE_RE.finditer(value):
        raw = next((part for part in match.groups() if part), "")
        if not re.search(r"20\d{2}", raw):
            continue
        parsed = date_value(raw)
        if parsed:
            explicit.append(parsed)

    # DATE_RE parses single dates; a range like "16-17 Mac 2024" otherwise
    # loses its year and can be misread as a day/month fragment.
    month_names = r"(?:september|februari|february|november|disember|december|januari|january|oktober|october|august|march|april|julai|june|july|ogos|mac|mei|may|jun)"
    range_re = re.compile(
        r"\b(\d{1,2})\s*(?:-|–|—|hingga|to)\s*"
        r"(\d{1,2})\s+(" + month_names + r")\s+(20\d{2})M?\b",
        re.I,
    )
    for match in range_re.finditer(value):
        try:
            explicit.append(dt.date(int(match.group(4)), MONTHS[match.group(3).lower()], int(match.group(2))))
        except (ValueError, KeyError):
            continue
    return bool(explicit) and not any(day >= TODAY for day in explicit)

def has_stale_year_without_explicit_future_event_date(text):
    """Suppress inferred future years when OCR also exposes only historical Gregorian years.

    OCR often flattens a poster containing an old multi-week schedule. A nearby
    day/month fragment can otherwise be rolled into the next year even though the
    poster's explicit year proves the programme is historical. An explicit future
    Gregorian event date remains eligible.
    """
    value = text or ""
    years = [int(y) for y in re.findall(r"\b(1[0-9]{3}|20\d{2})(?=M?\b)", value, re.I)]
    if not any(year < TODAY.year for year in years):
        return False
    for match in DATE_RE.finditer(value):
        raw = next((part for part in match.groups() if part), "")
        if not re.search(r"20\d{2}", raw):
            continue
        parsed = date_value(raw)
        if parsed and parsed >= TODAY:
            return False
    return True


def has_hijri_month_without_explicit_gregorian_year(text):
    """Do not infer a Gregorian year from a yearless date paired with Hijri month context."""
    value = text or ""
    hijri_month = re.search(
        r"\b(?:muharram|safar|rabi(?:ul|‘ul|')?(?:awal|akhir)|"
        r"jamadil(?:awal|akhir)|rejab|syaaban|shaaban|ramadhan|ramadan|"
        r"syawal|zulkaedah|zulhijjah)\b", value, re.I
    )
    if not hijri_month:
        return False
    return not re.search(r"\b20\d{2}M?\b", value, re.I)


def has_stale_or_malformed_adjacent_year(source, match_end):
    """Do not infer a future year when an explicit year follows after poster punctuation.

    Telegram captions/posters often write dates as '26hb.Mei,2019M'. The
    date regex can otherwise match only '26hb.Mei' and incorrectly roll it
    forward to the next year. Malformed long years such as 20120M are stale
    evidence too, not permission to infer a future date.
    """
    tail = (source or "")[match_end:match_end + 20]
    marker = re.match(r"[\s,./-]*(20\d{2,})\s*M?\b", tail, re.I)
    if not marker:
        return False
    year_token = marker.group(1)
    return len(year_token) != 4 or int(year_token) < TODAY.year


def extract_dates(text,title="",include_out_of_window=False):
    """Return cue-qualified dates; callers may inspect historical dates for diagnostics."""
    text=html.unescape(re.sub(r"<[^>]+>"," ",text or ""))
    out=[]
    for source,title_only in ((text,False),(title,True)):
        for m in DATE_RE.finditer(source):
            if has_stale_or_malformed_adjacent_year(source, m.end()):
                continue
            raw=next((x for x in m.groups() if x),"")
            d=date_value(raw)
            if not d:continue
            around=source[max(0,m.start()-130):min(len(source),m.end()+130)]
            # Require an event-specific cue near the date. A religious keyword
            # elsewhere on the page must not turn an article publication date
            # or script metadata into an event date.
            if (title_only and TERMS.search(title)) or EVENT_CUE.search(around):
                if include_out_of_window or TODAY-dt.timedelta(days=14)<=d<=TODAY+dt.timedelta(days=180):
                    out.append(d)
    return sorted(set(out))

def should_use_rss_fallback(search_errors):
    """Use the RSS search fallback for only the first eight failed web searches."""
    try:
        count = int(search_errors)
    except (TypeError, ValueError):
        return False
    return 1 <= count <= 8


def ddg_search(query,stats):
    url="https://html.duckduckgo.com/html/?q="+urllib.parse.quote(query)
    try:
        _,raw=fetch(url,timeout=8)
        p=SearchParser();p.feed(raw.decode("utf-8",errors="replace"))
        stats["searchPagesRead"]+=1
        results=[]
        for item in p.links:
            link=item.get("url","")
            if link.startswith("//"):link="https:"+link
            if link.startswith("/l/?"):
                q=urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
                link=(q.get("uddg") or [""])[0]
            if link.startswith("http") and host_ok(link):
                results.append({"url":link,"title":html.unescape(item.get("title","")).strip(),"snippet":item.get("snippet","")})
        # DuckDuckGo occasionally changes its result-link CSS classes. Fall back to
        # all public anchors if the structured result selector returned nothing.
        if not results:
            for item in p.all_links:
                link=item.get("url","")
                if link.startswith("//"):link="https:"+link
                if link.startswith("/l/?"):
                    q=urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
                    link=(q.get("uddg") or [""])[0]
                if link.startswith("http") and host_ok(link):
                    results.append({"url":link,"title":html.unescape(item.get("title","")).strip(),"snippet":""})
        return results
    except Exception as exc:
        stats["searchErrors"]+=1
        print("DuckDuckGo search unavailable:",str(exc)[:160])
        # The latest collector spent all 29 search requests timing out at DuckDuckGo.
        # Fall back to Google News RSS for the first eight high-value district and
        # official-source queries, while bounding extra network traffic per run.
        if should_use_rss_fallback(stats["searchErrors"]):
            template="https://news.google.com/rss/search?q={query}&hl=ms&gl=BN&ceid=BN:ms"
            return rss_search(query,template,stats)
        return []

def rss_search(query,template,stats):
    try:
        _,raw=fetch(template.format(query=urllib.parse.quote(query)),timeout=15)
        root=ET.fromstring(raw); results=[]
        for item in root.findall(".//item"):
            link=(item.findtext("link") or "").strip()
            if link:
                host=(urllib.parse.urlparse(link).hostname or "").lower()
                if host=="news.google.com":
                    try:
                        final,_=fetch(link,timeout=12)
                        if host_ok(final):link=final
                    except Exception:
                        pass
                results.append({"url":link,"title":html.unescape(item.findtext("title") or "").strip(),"snippet":html.unescape(item.findtext("description") or "").strip()})
        stats["rssSearches"]+=1
        return results
    except Exception as exc:
        stats["searchErrors"]+=1; print("RSS search unavailable:",str(exc)[:160]); return []


def is_readable_event_title(value):
    """Reject OCR noise as an event title while allowing concise Malay/English titles."""
    text = re.sub(r"[^\w\s]", " ", html.unescape(value or ""), flags=re.UNICODE)
    words = [w for w in text.split() if len(w) >= 2]
    letters = sum(ch.isalpha() for ch in text)
    alnum = sum(ch.isalnum() for ch in text)
    if len(words) < 2 or letters < 12 or alnum == 0:
        return False
    if letters / alnum < 0.72:
        return False
    # OCR-corrupted posters often become a long sequence of two-letter fragments.
    # Require at least two substantive words and limit short-token noise.
    substantive = [w for w in words if len(w) >= 4]
    short_ratio = sum(1 for w in words if len(w) <= 2) / len(words)
    if len(substantive) < 2 or short_ratio > 0.40:
        return False
    return True


def main():
    registry=json.loads(REGISTRY.read_text(encoding="utf-8"))
    entries=registry.get("entries",[])
    names=sorted({x.get("name","").strip() for x in entries if x.get("name")})
    brunei_places=re.compile(r"Brunei(?: Darussalam|-Muara)?|Bandar Seri Begawan|Kuala Belait|Temburong|Tutong|Belait|Seria|Bangar|Berakas|Gadong|Kiulap|Kilanas|Jerudong|Sengkurong|Muara|Mentiri|Lambak|Rimba|Kampong Ayer|Kampung Panchor|Panchor|Menglait|Manggis|Sungai Kebun|Kiarong|Sungai Hanching|Salambigar|Bunut|Lumapas|Bengkurong|Katok",re.I)
    brunei_mosque_names=[re.compile(re.escape(n),re.I) for n in names if len(n)>8]
    social={}
    if SOCIAL_REGISTRY.exists():
        try:social=json.loads(SOCIAL_REGISTRY.read_text(encoding="utf-8"))
        except Exception:pass
    individual_social={}
    if INDIVIDUAL_SOCIAL_REGISTRY.exists():
        try: individual_social=json.loads(INDIVIDUAL_SOCIAL_REGISTRY.read_text(encoding="utf-8"))
        except Exception as exc: print("Individual mosque social registry unavailable:",str(exc)[:160])
    social_source_records = social.get("sources",[]) + individual_social.get("sources",[])
    stats={"mosquesInDirectory":len(names),"queries":0,"searchPagesRead":0,"rssSearches":0,"searchErrors":0,
           "profilesDiscovered":0,"profilesRead":0,"postsRead":0,"postPagesRead":0,"eventsFound":0,
           "blockedOrUnavailable":0,"whatsappChannelsDiscovered":0,"whatsappChannelProfilesRead":0,"whatsappChannelPostsRead":0,"telegramChannelsDiscovered":0,"telegramChannelsRead":0,"telegramPagesRead":0,"telegramPostsRead":0,"telegramPageMessageIdCount":0,"telegramPaginationStopEmptyPage":0,"telegramPaginationStopMissingIds":0,"telegramPaginationStopDuplicatePage":0,"telegramPaginationStopPageCap":0,"telegramEventsFound":0,"telegramPostsRejectedNonBrunei":0,"telegramPostsRejectedForeignPlace":0,"telegramTrustedChannelPosts":0,"telegramPostsWithEventTerms":0,"telegramPostsWithDates":0,"telegramPostsRejectedNoEventTerms":0,"telegramPostsRejectedNoDate":0,"telegramPostsRejectedPastOrOutsideWindow":0,"telegramPostsRejectedForeignVenue":0,"telegramPostsRejectedMissingPermalink":0,"telegramPostsAccepted":0,"telegramPosterImagesDiscovered":0,"telegramPosterOcrAttempts":0,"telegramPosterOcrImagesRead":0,"telegramPosterOcrErrors":0,"telegramPosterOcrBudgetExhausted":0,"telegramPosterOcrSkippedIrrelevantCaption":0,"telegramPostsRejectedUnreadableTitle":0,"telegramPostsRejectedAmbiguousHijriDate":0,"mosqueNameSearchQueries":0,"officialPagesRead":0,"officialEventsFound":0,"officialSearchQueries":0}
    candidate_urls={}
    def add_result(item,mosque=""):
        url=item.get("url","")
        if not url or not host_ok(url):return
        parsed=urllib.parse.urlsplit(url)
        host=(parsed.hostname or "").lower()
        # Normalize public Telegram channel/post URLs to the public preview.
        telegram_channel = ""
        if host in ("t.me","www.t.me","telegram.me"):
            parts=[p for p in parsed.path.split("/") if p]
            if not parts or parts[0] in ("joinchat","c","addstickers","share","proxy") or parts[0].startswith("+"):return
            if parts[0]=="s" and len(parts)>1:channel=parts[1]
            elif parts[0]=="channel" and len(parts)>1:channel=parts[1]
            elif parts[0]=="s":return
            else:channel=parts[0]
            if not re.fullmatch(r"[A-Za-z0-9_]{4,}",channel):return
            url="https://t.me/s/"+channel
            telegram_channel = channel.lower()
        clean=canonical_candidate_url(url)
        if clean not in candidate_urls:
            candidate_urls[clean]={"title":item.get("title",""),"snippet":item.get("snippet",""),"mosque":mosque}
            # Count unique normalized channels, not repeated links from the
            # registry, official Linktree and search results.
            if telegram_channel:
                stats["telegramChannelsDiscovered"]+=1
    # Seed known public accounts and the official Pusat Da'wah social hub FIRST.
    # Previously, Google/Bing redirect URLs filled MAX_PAGES before these profiles.
    for source in social_source_records:
        url = social_source_url(source)
        if url:
            add_result({"url":url,"title":"Known public-profile candidate"})
    add_result({"url":"https://linktr.ee/pdi_kheu","title":"Official Pusat Da'wah Islamiah social hub"})
    # Verified public Brunei Telegram channels discovered during source research.
    # Channel previews are publicly readable; posts remain unverified until organiser confirmation.
    for channel,title in (
        ("InfoMajlisIlmuBrunei","INFO Majlis Ilmu Masjid Brunei"),
        ("bruneinegarazikir","Brunei Negara Zikir"),
        ("govbnofficial","GOV.BN Official"),
        ("infomaulid","Info Maulid")
    ):
        add_result({"url":"https://t.me/s/"+channel,"title":title})
    # Read the public Linktree once and discover its directly linked public channels.
    social_sources=[]
    social_video_posts=[]
    events={}
    # Official announcement pages are discovered through indexed detail URLs below.
    # Some SharePoint listing endpoints return 404 to anonymous automated clients.
    try:
        hub_url,hub_raw=fetch("https://linktr.ee/pdi_kheu",timeout=15)
        hub_text,hub_links=page_text(hub_raw)
        stats["profilesRead"]+=1
        for link in hub_links:
            absolute=urllib.parse.urljoin(hub_url,link)
            if host_ok(absolute) and urllib.parse.urlparse(absolute).hostname not in ("linktr.ee","www.linktr.ee"):
                add_result({"url":absolute,"title":"Linked from official Pusat Da'wah Islamiah social hub"})
                if (urllib.parse.urlparse(absolute).hostname or "").lower() in ("whatsapp.com","www.whatsapp.com") and "/channel/" in urllib.parse.urlparse(absolute).path:
                    stats["whatsappChannelsDiscovered"]+=1
                social_sources.append({"platform":platform(absolute),"url":absolute,"discoveredFrom":hub_url,"status":"public-link-discovered"})
                # YouTube public playlist RSS is readable without login or channel following.
                parsed_social=urllib.parse.urlparse(absolute)
                query_social=urllib.parse.parse_qs(parsed_social.query)
                playlist_id=(query_social.get("list") or [""])[0]
                if ("youtube.com" in (parsed_social.hostname or "") or "youtu.be" in (parsed_social.hostname or "")) and playlist_id:
                    try:
                        _,rss_raw=fetch("https://www.youtube.com/feeds/videos.xml?playlist_id="+urllib.parse.quote(playlist_id),timeout=12)
                        rss_root=ET.fromstring(rss_raw)
                        atom="{http://www.w3.org/2005/Atom}"
                        media="{http://search.yahoo.com/mrss/}"
                        for entry in rss_root.findall(atom+"entry"):
                            video_title=entry.findtext(atom+"title") or ""
                            video_link=next((x.get("href","") for x in entry.findall(atom+"link") if x.get("rel")=="alternate"),"")
                            video_desc=entry.findtext(media+"group/"+media+"description") or ""
                            social_video_posts.append({"title":video_title,"url":video_link,"description":video_desc})
                    except Exception as rss_exc:
                        print("Public YouTube playlist feed unavailable:",str(rss_exc)[:140])
    except Exception as exc:
        stats["blockedOrUnavailable"]+=1
        print("Official social hub unavailable:",str(exc)[:160])
    # PDI's own Linktree also points to its Minda Islami blog. Its public
    # Blogger RSS feed is readable without login and is a more reliable
    # first-party discovery path than anonymous Instagram/Facebook HTML.
    blog_feed="https://unitceramah.blogspot.com/feeds/posts/default?alt=rss"
    try:
        blog_url,blog_raw=fetch(blog_feed,timeout=15)
        blog_root=ET.fromstring(blog_raw)
        stats["profilesRead"]+=1
        social_sources.append({"platform":"Official PDI blog · RSS","url":"https://unitceramah.blogspot.com/","discoveredFrom":"https://linktr.ee/pdi_kheu","status":"public-feed-readable"})
        for item in blog_root.findall(".//item"):
            title=html.unescape(item.findtext("title") or "").strip()
            link=(item.findtext("link") or "").strip()
            desc=html.unescape(item.findtext("description") or "").strip()
            combined_blog=title+" "+desc
            dates=extract_dates(combined_blog,title)
            if not dates or not link or not TERMS.search(combined_blog):continue
            start=dates[0]
            if start < TODAY:
                continue  # active feed only; never publish a completed social event as upcoming
            identity=hashlib.sha256((title.lower()+"|"+start.isoformat()+"|"+link).encode()).hexdigest()[:16]
            events["pdi-blog-"+identity]={
                "id":"pdi-blog-"+identity,"contentType":"event","published":False,
                "title":title[:220],"eventDate":start.isoformat(),"endDate":start.isoformat(),
                "venue":"","organiser":"Pusat Da'wah Islamiah — verify with organiser",
                "sourceName":"Minda Islami · Pusat Da'wah Islamiah",
                "sourceUrl":link,"description":re.sub(r"\\s+"," ",desc)[:360],
                "sourceTier":"official-social-linked-blog","verificationStatus":"unverified-missing-brunei-venue",
                "collectedAt":dt.datetime.now(dt.timezone.utc).isoformat()
            }
            stats["postsRead"]+=1
    except Exception as blog_exc:
        stats["blockedOrUnavailable"]+=1
        print("Official PDI blog RSS unavailable:",str(blog_exc)[:160])
    # Discover individual announcements directly from the current official
    # KHEU/MORA homepages; search indexing alone misses newly published items.
    stats["officialListingPagesRead"] = 0
    stats["officialAnnouncementLinksDiscovered"] = 0
    for listing_url in (
        # The legacy KHEU SharePoint listing was retired (HTTP 404). Prefer
        # the current MORA WordPress listing and its RSS discovery endpoint.
        "https://www.mora.gov.bn/all-news/",
        "https://www.mora.gov.bn/category/news/",
        "https://www.mora.gov.bn/",
        # The legacy KHEU SharePoint Pengumuman.aspx endpoint now returns 404.
        # The current KHEU portal exposes institutional announcements at /all-news/.
        "https://www.kheu.gov.bn/all-news/",
        "https://www.kheu.gov.bn/",
    ):
        try:
            listing_final, listing_raw = fetch(listing_url, timeout=15)
            if not host_ok(listing_final):
                continue
            listing_parser = PageParser()
            listing_parser.feed(listing_raw.decode("utf-8", errors="replace"))
            stats["officialListingPagesRead"] += 1
            for href in listing_parser.links:
                absolute = urllib.parse.urljoin(listing_final, href)
                parsed_link = urllib.parse.urlparse(absolute)
                host = (parsed_link.hostname or "").lower()
                if host not in ("mora.gov.bn", "www.mora.gov.bn", "kheu.gov.bn", "www.kheu.gov.bn"):
                    continue
                path_lower = parsed_link.path.lower()
                query_lower = parsed_link.query.lower()
                is_announcement = (
                    "pengumuman.aspx" in path_lower
                    or "itemid=" in query_lower
                    or any(term in path_lower for term in (
                        "ceramah", "tazkirah", "kuliah", "munajat", "masjid",
                        "surau", "dakwah", "da'wah", "program", "majlis"
                    ))
                )
                if not is_announcement:
                    continue
                before = len(candidate_urls)
                add_result({"url": absolute, "title": "Official KHEU/MORA homepage announcement"})
                if len(candidate_urls) > before:
                    stats["officialAnnouncementLinksDiscovered"] += 1

        except Exception as listing_exc:
            stats["blockedOrUnavailable"] += 1
            print("Official KHEU/MORA homepage discovery unavailable:", listing_url, str(listing_exc)[:140])

    # Read the current first-party MORA news RSS separately. This avoids
    # depending on the retired KHEU SharePoint listing or search-engine indexing.
    mora_rss_url = "https://www.mora.gov.bn/category/news/feed/"
    try:
        rss_final, rss_raw = fetch(mora_rss_url, timeout=15)
        root = ET.fromstring(rss_raw)
        rss_items = root.findall(".//item")
        social_sources.append({"platform":"Official MORA RSS","url":mora_rss_url,
                               "discoveredFrom":"https://www.mora.gov.bn/all-news/",
                               "status":"public-feed-readable","itemsRead":len(rss_items)})
        stats["moraRssItemsRead"] = len(rss_items)
        for item in rss_items[:50]:
            link = (item.findtext("link") or "").strip()
            title = (item.findtext("title") or "").strip()
            if link and host_ok(link):
                before = len(candidate_urls)
                add_result({"url":link,"title":title or "MORA official news announcement"})
                if len(candidate_urls) > before:
                    stats["officialAnnouncementLinksDiscovered"] += 1
    except Exception as rss_exc:
        stats["moraRssItemsRead"] = 0
        stats["blockedOrUnavailable"] += 1
        print("Official MORA RSS unavailable:",str(rss_exc)[:160])

    # Search-index fallback: four district-wide searches rather than 119
    # serially rate-limited requests. Only direct social URLs are accepted.
    district_queries=[
        "Brunei mosque masjid ceramah tazkirah kuliah site:instagram.com OR site:facebook.com",
        "Brunei-Muara masjid ceramah tazkirah site:instagram.com OR site:facebook.com",
        "Tutong Belait Temburong masjid ceramah tazkirah site:instagram.com OR site:facebook.com",
        "Brunei masjid surau munajat program belia site:tiktok.com OR site:youtube.com OR site:t.me",
        "Brunei masjid surau ceramah tazkirah site:t.me",
        "Brunei-Muara masjid surau kuliah ceramah site:t.me",
        "Tutong Belait masjid surau ceramah tazkirah site:t.me",
        "Temburong masjid surau kuliah agama site:t.me",
        "site:mora.gov.bn/SitePages/Pengumuman.aspx masjid surau ceramah tazkirah",
        "site:kheu.gov.bn/all-news masjid surau ceramah tazkirah",
        "site:mora.gov.bn/SitePages/Pengumuman.aspx kuliah munajat program masjid",
        "site:kheu.gov.bn/all-news kuliah munajat program masjid"
    ]
    for query in district_queries:
        stats["queries"]+=1
        if "site:mora.gov.bn" in query or "site:kheu.gov.bn" in query:
            stats["officialSearchQueries"]+=1
        for item in ddg_search(query,stats):add_result(item)
    # Google News RSS is a second index path for official government announcements.
    news_template="https://news.google.com/rss/search?q={query}&hl=en-BN&gl=BN&ceid=BN:en"
    for query in (
        "site:mora.gov.bn/SitePages/Pengumuman.aspx (masjid OR surau OR ceramah OR tazkirah OR kuliah OR munajat)",
        "site:kheu.gov.bn/all-news (masjid OR surau OR ceramah OR tazkirah OR kuliah OR munajat)",
        "site:mora.gov.bn Brunei mosque religious programme event",
        "site:kheu.gov.bn Brunei masjid surau upcoming programme"
    ):
        stats["queries"]+=1
        stats["officialSearchQueries"]+=1
        for item in rss_search(query,news_template,stats):add_result(item)
    # Search for individual mosque/surau accounts by their MORA/JHEM directory names.
    # Small batches keep queries useful and avoid inventing social handles.
    for district in ("Brunei-Muara","Tutong","Belait","Temburong"):
        district_names=[n for n in names if next((x.get("district") for x in entries if x.get("name","").strip()==n),None)==district]
        for offset in range(0,len(district_names),8):
            batch=district_names[offset:offset+8]
            if not batch:continue
            terms=" OR ".join('"'+n.replace('"','')+'"' for n in batch)
            query=f"({terms}) (masjid OR surau OR belia) (site:facebook.com OR site:instagram.com)"
            stats["queries"]+=1
            stats["mosqueNameSearchQueries"]+=1
            for item in ddg_search(query,stats):add_result(item)
    stats["profilesDiscovered"]=len(candidate_urls)
    for discovered_url,meta in candidate_urls.items():
        host=(urllib.parse.urlparse(discovered_url).hostname or "").lower()
        if host in ("t.me","www.t.me","telegram.me"):continue
        if any(host==d or host.endswith("."+d) for d in ("mora.gov.bn","kheu.gov.bn")):
            publisher="MORA" if "mora.gov.bn" in host else "KHEU"
            social_sources.append({"platform":"Official website","url":discovered_url,"discoveredFrom":"Official-domain announcement search","status":"public-page-candidate","publisher":publisher})
        else:
            social_sources.append({"platform":platform(discovered_url),"url":discovered_url,"discoveredFrom":"Mosque-name and district social search","status":"public-page-candidate","title":meta.get("title","")[:180]})
    # Convert only YouTube playlist items with an explicit future event date.
    for video in social_video_posts:
        combined_video=(video.get("title","")+" "+video.get("description",""))
        if not TERMS.search(combined_video):continue
        dates=extract_dates(combined_video,video.get("title",""))
        if not dates or not video.get("url"):continue
        start=dates[0]
        key=(video.get("title","")[:180].lower(),start.isoformat(),video["url"])
        identity=hashlib.sha256("|".join(key).encode()).hexdigest()[:16]
        events["|".join(key)]={
            "id":"public-social-"+identity,"contentType":"event","published":False,
            "title":video.get("title","Public PDI YouTube announcement")[:220],
            "eventDate":start.isoformat(),"endDate":start.isoformat(),"venue":"",
            "organiser":"Pusat Da'wah Islamiah — verify with organiser",
            "sourceName":"YouTube · Pusat Da'wah Islamiah","sourceUrl":video["url"],
            "description":re.sub(r"\\s+"," ",combined_video)[:360],
            "sourceTier":"public-social-page","verificationStatus":"unverified-missing-venue",
            "collectedAt":dt.datetime.now(dt.timezone.utc).isoformat()
        }
        stats["postsRead"]+=1
    # Telegram public channel previews (/s/) can be read without joining.
    # Private groups, invite links and login-gated content are intentionally excluded.
    telegram_urls=[u for u in candidate_urls if (urllib.parse.urlparse(u).hostname or "").lower() in ("t.me","www.t.me","telegram.me")]
    for telegram_url in telegram_urls:
        channel_name=urllib.parse.urlparse(telegram_url).path.split("/")[-1] or "Telegram"
        telegram_source={"platform":"Telegram","url":telegram_url,"discoveredFrom":"Public Brunei Telegram discovery","status":"checking-public-preview","channel":channel_name}
        social_sources.append(telegram_source)
        try:
            # Telegram's public preview is paginated. Reading only /s/<channel>
            # sees the newest page and can miss still-upcoming announcements posted
            # earlier. Walk back by the oldest message ID, with a strict page cap.
            final=telegram_url
            channel=urllib.parse.urlparse(telegram_url).path.split("/")[-1] or "Telegram"
            channel_messages=[]
            seen_message_ids=set()
            page_url=telegram_url
            for page_index in range(MAX_PAGES):
                page_final,raw=fetch(page_url,timeout=15)
                if not host_ok(page_final):break
                if page_index==0:
                    final=page_final
                    stats["telegramChannelsRead"]+=1
                    telegram_source["status"]="public-preview-readable"
                    telegram_source["checkedUrl"]=page_final
                stats["telegramPagesRead"]=stats.get("telegramPagesRead",0)+1
                parser=TelegramParser()
                try:
                    parser.feed(raw.decode("utf-8",errors="replace"))
                    parser.close()
                except Exception as parse_exc:
                    print("Telegram message parser warning:",str(parse_exc)[:120])
                page_messages=parser.messages
                if not page_messages:
                    stats["telegramPaginationStopEmptyPage"]+=1
                    print("Telegram pagination stopped: empty parsed page",channel,"page",page_index+1)
                    break
                added=0
                for item in page_messages:
                    post_key=item.get("data_post") or item.get("post_url")
                    if not post_key or post_key in seen_message_ids:continue
                    seen_message_ids.add(post_key)
                    channel_messages.append(item)
                    added+=1
                # data-post is channel/message-id; use the oldest numeric ID
                # from this page as Telegram's exclusive before cursor.
                ids=[]
                for item in page_messages:
                    raw_id=(item.get("data_post") or "").rsplit("/",1)[-1]
                    if raw_id.isdigit():ids.append(int(raw_id))
                stats["telegramPageMessageIdCount"]+=len(ids)
                if not ids:
                    stats["telegramPaginationStopMissingIds"]+=1
                    print("Telegram pagination stopped: parsed messages had no numeric data-post IDs",channel,"page",page_index+1,"messages",len(page_messages),"sample",repr(page_messages[0].get("data_post","")))
                    break
                if added==0:
                    stats["telegramPaginationStopDuplicatePage"]+=1
                    print("Telegram pagination stopped: page contained no new message IDs",channel,"page",page_index+1,"messages",len(page_messages))
                    break
                oldest=min(ids)
                page_url="https://t.me/s/"+channel+"?before="+str(oldest)
                if page_index==MAX_PAGES-1:
                    stats["telegramPaginationStopPageCap"]+=1
                    print(f"Telegram pagination reached {MAX_PAGES}-page safety cap",channel,"oldest message ID",oldest)
            # The OCR budget is small relative to channel history. Spend it on
            # event-like captions and poster-only messages first, not arbitrary
            # unrelated photos encountered earlier in the newest-first scan.
            channel_messages.sort(key=telegram_message_priority)
            channel_ocr_attempts = 0
            for message in channel_messages:
                post_text=re.sub(r"\s+"," ",message.get("text","")).strip()
                photo_urls=message.get("photo_urls", [])
                stats["telegramPostsRead"]+=1
                stats["telegramPosterImagesDiscovered"] += len(photo_urls)
                # Poster-only announcements often have no useful caption. OCR
                # a bounded newest-first sample; never infer locality from channel identity.
                ocr_used = stats["telegramPosterOcrAttempts"]
                channel_remaining = MAX_TELEGRAM_OCR_IMAGES_PER_CHANNEL - channel_ocr_attempts
                global_remaining = MAX_TELEGRAM_OCR_IMAGES - ocr_used
                batch_limit = telegram_ocr_batch_limit(global_remaining, channel_remaining, len(photo_urls))
                if photo_urls and not should_ocr_telegram_message(message):
                    stats["telegramPosterOcrSkippedIrrelevantCaption"] += len(photo_urls)
                elif photo_urls and batch_limit > 0:
                    attempts_before = stats["telegramPosterOcrAttempts"]
                    poster_text=ocr_telegram_images(photo_urls[:batch_limit],stats)
                    channel_ocr_attempts += stats["telegramPosterOcrAttempts"] - attempts_before
                    if poster_text:
                        post_text=(post_text+" "+poster_text).strip()
                elif photo_urls:
                    stats["telegramPosterOcrBudgetExhausted"] += 1
                if not post_text:
                    stats["telegramPostsRejectedNoEventTerms"]+=1
                    continue
                if not TERMS.search(post_text):
                    stats["telegramPostsRejectedNoEventTerms"]+=1
                    continue
                stats["telegramPostsWithEventTerms"]+=1
                # Keep the Brunei feed local: require a recognised Brunei locality
                # or an exact mosque name from MORA/JHEM's 119-entry directory.
                # Channel provenance is not locality evidence. Even an official
                # Brunei channel may repost foreign events; require the announcement
                # itself to identify Brunei or a directory-listed Brunei mosque.
                if has_foreign_venue(post_text):
                    stats["telegramPostsRejectedForeignPlace"] = stats.get("telegramPostsRejectedForeignPlace", 0) + 1
                    stats["telegramPostsRejectedForeignVenue"] += 1
                    if stats["telegramPostsRejectedForeignVenue"] <= 12:
                        print("Telegram explicit foreign-venue event excluded:", channel, repr(post_text[:240]))
                    continue
                if not brunei_places.search(post_text) and not any(rx.search(post_text) for rx in brunei_mosque_names):
                    stats["telegramPostsRejectedNonBrunei"]+=1
                    continue
                # A yearless Gregorian date paired with a Hijri month is ambiguous:
                # do not roll it into the next Gregorian year (e.g. "1 Jun / 6 Ramadhan").
                if has_hijri_month_without_explicit_gregorian_year(post_text):
                    stats["telegramPostsRejectedAmbiguousHijriDate"] += 1
                    if stats["telegramPostsRejectedAmbiguousHijriDate"] <= 12:
                        print("Telegram date suppressed: Hijri month present without an explicit Gregorian year:", channel)
                    continue
                # Inspect cue-qualified historical dates too, so old announcements
                # are not misleadingly counted as messages with no date at all.
                detected_dates=extract_dates(post_text,include_out_of_window=True)
                # Telegram captions commonly announce "malam ini" or "esok"
                # without repeating a Gregorian date. Resolve only when Telegram
                # supplied a recent, timezone-aware original post timestamp.
                if not detected_dates:
                    relative_day=extract_relative_event_date(post_text,message.get("posted_at"))
                    if relative_day:
                        detected_dates=[relative_day]
                        print("Telegram relative event date resolved from recent post timestamp:",channel,relative_day.isoformat())
                if has_stale_year_without_explicit_future_event_date(post_text):
                    stats["telegramPostsRejectedPastOrOutsideWindow"]+=1
                    if stats["telegramPostsRejectedPastOrOutsideWindow"] <= 20:
                        print("Telegram OCR contains stale Gregorian year(s) without an explicit future event date; inferred dates suppressed:",channel)
                    continue
                if has_only_past_explicit_gregorian_dates(post_text):
                    stats["telegramPostsRejectedPastOrOutsideWindow"]+=1
                    if stats["telegramPostsRejectedPastOrOutsideWindow"] <= 12:
                        print("Telegram post has an explicit past Gregorian event date; inferred future dates suppressed:",channel)
                    continue
                if not detected_dates:
                    stats["telegramPostsRejectedNoDate"]+=1
                    if stats["telegramPostsRejectedNoDate"] <= 12:
                        sample=post_text[:320].replace("\n", " ")
                        print("Telegram message with no recognised Gregorian event date:", channel, repr(sample))
                    continue
                stats["telegramPostsWithDates"]+=1
                dates=[d for d in detected_dates if TODAY<=d<=TODAY+dt.timedelta(days=180)]
                if not dates:
                    stats["telegramPostsRejectedPastOrOutsideWindow"]+=1
                    if stats["telegramPostsRejectedPastOrOutsideWindow"] <= 12:
                        print("Telegram historical/out-of-window event excluded:",channel,[d.isoformat() for d in detected_dates])
                    continue
                data_post=message.get("data_post","").strip().lstrip("/")
                post_url=(message.get("post_url") or "").strip()
                # Never substitute the channel preview URL for an individual post.
                # A channel URL is not the source of this announcement and cannot
                # be used as an event permalink in MIMBAR.
                if not post_url and re.fullmatch(re.escape(channel)+r"/\d+",data_post):
                    post_url="https://t.me/"+data_post
                parsed_post=urllib.parse.urlparse(post_url)
                valid_post_host=(parsed_post.hostname or "").lower() in ("t.me","www.t.me","telegram.me")
                valid_post_path=bool(re.fullmatch(r"/"+re.escape(channel)+r"/\d+",parsed_post.path))
                if not (valid_post_host and valid_post_path):
                    stats["telegramPostsRejectedMissingPermalink"]+=1
                    if stats["telegramPostsRejectedMissingPermalink"]<=12:
                        print("Telegram dated announcement skipped: no individual post permalink",channel,repr(data_post),repr(post_url))
                    continue
                start=dates[0]
                clean_post=re.split(r"Link Channel|Link Saluran|────────────────",post_text,1,flags=re.I)[0]
                clean_post=re.sub(r"^\s*(?:Info Maulid|INFO Majlis Ilmu Masjid Brunei|Brunei Negara Zikir|GOV\.BN Official)\s*","",clean_post,flags=re.I).strip()
                title=re.sub(r"\s+"," ",clean_post).strip(" |•-")[:180]
                if not is_readable_event_title(title):
                    stats["telegramPostsRejectedUnreadableTitle"] += 1
                    if stats["telegramPostsRejectedUnreadableTitle"] <= 12:
                        print("Telegram announcement rejected: OCR/caption title is not sufficiently readable", channel, repr(title[:180]))
                    continue
                venue=extract_brunei_venue(post_text,brunei_places,brunei_mosque_names)
                verified_venue=bool(venue) and not has_foreign_venue(post_text)
                identity=hashlib.sha256((title.lower()+"|"+start.isoformat()+"|"+post_url).encode()).hexdigest()[:16]
                events["telegram-"+identity]={
                    "id":"telegram-"+identity,"contentType":"event","published":verified_venue,
                    "title":title[:220],"eventDate":start.isoformat(),"endDate":start.isoformat(),
                    "venue":venue,"organiser":"Public Telegram announcement — organiser confirmation recommended",
                    "sourceName":"Telegram · @"+channel,"sourceUrl":post_url,
                    "description":post_text[:500],"sourceTier":"public-telegram-channel",
                    "verificationStatus":"brunei-venue-explicit" if verified_venue else "unverified-missing-brunei-venue",
                    "collectedAt":dt.datetime.now(dt.timezone.utc).isoformat()
                }
                stats["telegramEventsFound"]+=1
                stats["telegramPostsAccepted"]+=1
        except Exception as tg_exc:
            stats["blockedOrUnavailable"]+=1
            telegram_source["status"]="inaccessible-or-rate-limited"
            telegram_source["reason"]=str(tg_exc)[:180]
            print("Public Telegram preview unavailable:",telegram_url,str(tg_exc)[:140])
    pages=0
    for url,meta in list(candidate_urls.items()):
        if (urllib.parse.urlparse(url).hostname or "").lower() in ("t.me","www.t.me","telegram.me"):
            continue  # Telegram is parsed above at per-message granularity.
        if pages>=MAX_PAGES:break
        # Read profile pages as discovery surfaces so their public post links can be
        # extracted. A profile itself is NEVER eligible to become an event record.
        # Track the retrieval outcome per exact account/page; discovery is not a successful check.
        source_record=next((item for item in reversed(social_sources)
                            if item.get("url")==url and item.get("status")=="public-page-candidate"),None)
        direct_post = is_event_post_url(url)
        pages+=1
        try:
            final,raw=fetch(url,timeout=12)
            if not host_ok(final):
                if source_record:
                    source_record["status"]="redirected-outside-allowed-domains"
                    source_record["checkedUrl"]=final
                continue
            if is_login_gated_redirect(discovered_url, final):
                stats["blockedOrUnavailable"] += 1
                if source_record:
                    source_record["status"] = "login-gated-or-auth-required"
                    source_record["checkedUrl"] = final
                    source_record["reason"] = "Platform redirected this request to a login page; profile/post content was not readable anonymously."
                continue
            text,links=page_text(raw)
            # Count individual announcement pages separately from profile pages.
            # A direct post URL is already the post page; it must not be reported
            # as a profile read or disappear from postPagesRead diagnostics.
            if direct_post:
                stats["postPagesRead"] += 1
            else:
                stats["profilesRead"] += 1
            if source_record:
                source_record["status"]="individual-post-readable" if direct_post else "public-profile-readable"
                source_record["checkedUrl"]=final
            fetched_host=(urllib.parse.urlparse(final).hostname or "").lower()
            if fetched_host in ("whatsapp.com","www.whatsapp.com"):
                stats["whatsappChannelProfilesRead"]+=1
                print("Public WhatsApp channel profile read; Meta web preview exposes channel identity but no post archive:", final)
            is_official_page=fetched_host in ("mora.gov.bn","www.mora.gov.bn","kheu.gov.bn","www.kheu.gov.bn")
            if is_official_page:
                stats["officialPagesRead"]+=1
            title=meta.get("title") or text[:180]
            combined=(title+" "+meta.get("snippet","")+" "+text[:18000])
            # Only a concrete post URL or an individual official announcement page
            # is processed below; generic social profiles and link hubs are discovery-only.
            page_urls=[final] if direct_post else []
            for link in links:
                absolute=urllib.parse.urljoin(final,link)
                if host_ok(absolute) and absolute not in page_urls and (re.search(r"/(p|reel|reels|tv|posts|videos|photo|status|shorts|permalink)/",urllib.parse.urlparse(absolute).path,re.I) or (urllib.parse.urlparse(absolute).path.lower().endswith(("/photo.php","/story.php")) and bool(urllib.parse.parse_qs(urllib.parse.urlparse(absolute).query).get("fbid") or urllib.parse.parse_qs(urllib.parse.urlparse(absolute).query).get("story_fbid")))):
                    page_urls.append(absolute)
            # If this is a profile, follow a small number of public post links exposed in its HTML.
            for post_url in page_urls[:8]:
                if post_url!=final and stats["postPagesRead"]>=MAX_PAGES:break
                post_text=combined
                source_url=final
                if post_url!=final:
                    try:
                        source_url,post_raw=fetch(post_url,timeout=10)
                        post_text,post_links=page_text(post_raw)
                        stats["postPagesRead"]+=1
                    except Exception as post_exc:
                        stats["blockedOrUnavailable"]+=1
                        social_sources.append({"platform":platform(post_url),"url":post_url,
                            "discoveredFrom":final,"status":"individual-post-inaccessible-or-rate-limited",
                            "reason":str(post_exc)[:180]})
                        continue
                    else:
                        social_sources.append({"platform":platform(source_url),"url":source_url,
                            "discoveredFrom":final,"status":"individual-post-readable"})
                if not TERMS.search(post_text):continue
                title_candidate=meta.get("title") or ""
                dates=extract_dates(post_text,title_candidate)
                source_host=(urllib.parse.urlparse(source_url).hostname or "").lower()
                is_official=source_host in ("mora.gov.bn","www.mora.gov.bn","kheu.gov.bn","www.kheu.gov.bn")
                dates=[d for d in dates if d>=TODAY]
                if not dates:continue
                start=dates[0]; end=start
                # Accept a range only if the announcement explicitly says until/through.
                for cue in re.finditer(r"(?:hingga|sehingga|sampai|until|through|to)\s+",post_text,re.I):
                    later=extract_dates(post_text[cue.end():cue.end()+120],"")
                    if later and later[0]>=start:end=later[0];break
                key=(re.sub(r"\s+"," ",title_candidate.lower())[:180],start.isoformat(),source_url)
                identity=hashlib.sha256("|".join(key).encode()).hexdigest()[:16]
                events["|".join(key)]={
                    "id":"public-social-"+identity,"contentType":"event","published":False,
                    "title":(title_candidate or next((line[:180] for line in post_text.split(".") if TERMS.search(line)), "Public mosque/community announcement"))[:220],
                    "eventDate":start.isoformat(),"endDate":end.isoformat(),
                    "venue":"","organiser":"Public social announcement — verify with organiser",
                    "sourceName":(("MORA" if "mora.gov.bn" in source_host else "KHEU")+" · Official announcement") if is_official else platform(source_url),"sourceUrl":source_url,
                    "description":re.sub(r"\s+"," ",(meta.get("snippet","")+" "+post_text))[:360],
                    "sourceTier":"official-government" if is_official else "public-social-page","verificationStatus":"unverified-missing-venue" if not is_official else "official-source-date-needs-venue",
                    "collectedAt":dt.datetime.now(dt.timezone.utc).isoformat()
                }
                stats["postsRead"]+=1
                if is_official:
                    stats["officialEventsFound"]+=1
        except Exception as exc:
            stats["blockedOrUnavailable"]+=1
            if source_record:
                source_record["status"]="inaccessible-or-rate-limited"
                source_record["reason"]=str(exc)[:180]
            print("Public page unavailable:",url,str(exc)[:160])
        time.sleep(0.2)
    # Final guard also covers blog/profile candidates: no past-dated items in active feed.
    before_active_filter = len(events)
    active_events = {}
    for key, event in events.items():
        try: event_day = dt.date.fromisoformat(event.get("endDate") or event.get("eventDate") or "")
        except ValueError:
            try: event_day = dt.date.fromisoformat(event.get("eventDate") or "")
            except ValueError: continue
        if event_day >= TODAY: active_events[key] = event
    events = active_events
    stats["pastEventsRemoved"] = before_active_filter - len(events)
    # Preserve only real discoveries; do not fabricate records when platforms block public access.
    stats["eventsFound"]=len(events)
    payload={"schemaVersion":3,"generatedAt":dt.datetime.now(dt.timezone.utc).isoformat(),
             "collector":"MIMBAR public social profile and post reader",
             "events":sorted(events.values(),key=lambda e:(e["eventDate"],e["title"])),
             "sources":social_sources,
             "status":"active","diagnostics":stats,
             "note":"Reads first-party MORA and KHEU announcement listings and detail pages, searches public social pages by the names of all MORA/JHEM directory mosques and surau across all four districts, and reads public Telegram channel previews without joining. Social account ownership is not inferred; inaccessible pages are reported, not bypassed. Events from official pages are distinguished from social candidates; dates and venue details remain linked to the source. Private groups and login-gated content are excluded."}
    OUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("MIMBAR public social discovery:",json.dumps(stats))
    print("Telegram extraction funnel:",json.dumps({k:stats[k] for k in ("telegramChannelsRead","telegramPagesRead","telegramPageMessageIdCount","telegramPaginationStopEmptyPage","telegramPaginationStopMissingIds","telegramPaginationStopDuplicatePage","telegramPaginationStopPageCap","telegramPostsRead","telegramPostsRejectedNoEventTerms","telegramPostsWithEventTerms","telegramPostsRejectedNonBrunei","telegramPostsRejectedForeignPlace","telegramPostsRejectedNoDate","telegramPostsWithDates","telegramPostsRejectedPastOrOutsideWindow","telegramPostsRejectedForeignVenue","telegramPostsRejectedMissingPermalink","telegramPostsAccepted","telegramEventsFound","telegramPostsRejectedAmbiguousHijriDate","telegramPosterImagesDiscovered","telegramPosterOcrAttempts","telegramPosterOcrImagesRead","telegramPosterOcrErrors","telegramPosterOcrBudgetExhausted")}))
    print("Wrote",len(events),"dated public social event candidate(s).")

if __name__=="__main__":main()
