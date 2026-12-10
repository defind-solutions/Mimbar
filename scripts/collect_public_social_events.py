#!/usr/bin/env python3
"""Discover dated Brunei mosque/community events from public indexed social posts.
Searches each named mosque in MIMBAR's JHEM-derived registry plus public platform indexes.
Never logs in, bypasses access controls, or treats a publication timestamp as an event date.
"""
import datetime as dt
import hashlib
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public-social-events.json"
REGISTRY = ROOT / "data" / "mosque-source-registry.json"
SOCIAL_REGISTRY = ROOT / "data" / "social-source-registry.json"
TODAY = dt.datetime.now(dt.timezone.utc).date()
TERMS = re.compile(r"ceramah|tazkirah|kuliah|majlis ilmu|munajat|masjid|surau|balai ibadat|forum perdana|pengajian|daurah|kuliah maghrib|kuliah subuh|program belia|belia masjid", re.I)
MONTHS = {"januari":1,"january":1,"februari":2,"february":2,"mac":3,"march":3,"april":4,"mei":5,"may":5,"jun":6,"june":6,"julai":7,"july":7,"ogos":8,"august":8,"september":9,"oktober":10,"october":10,"november":11,"disember":12,"december":12}
DATE_RE = re.compile(r"\b(?:((?:20\d{2})[-/](?:\d{1,2})[-/](?:\d{1,2}))|(\d{1,2}[./-]\d{1,2}[./-]20\d{2})|(\d{1,2}\s+(?:Januari|January|Februari|February|Mac|March|April|Mei|May|Jun|June|Julai|July|Ogos|August|September|Oktober|October|November|Disember|December)\s+20\d{2}))\b", re.I)
EVENT_CUE = re.compile(r"akan|berlangsung|diadakan|dijalankan|bermula|tarikh|pada|hingga|sehingga|from|until|between|held|date", re.I)
ALLOWED = ("instagram.com","facebook.com","t.me","tiktok.com","youtube.com","youtu.be","x.com","twitter.com")

class PageText(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.meta=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag.lower()=="meta":
            key=(a.get("property") or a.get("name") or "").lower()
            if key in ("og:description","description","og:title","twitter:description","twitter:title"):
                self.meta.append(a.get("content",""))
    def handle_data(self, data):
        if data.strip(): self.parts.append(data.strip())

def fetch(url, timeout=15):
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; MIMBAR-Brunei-Events/2.0; +https://defind-solutions.github.io/Mimbar/)"})
    with urllib.request.urlopen(req,timeout=timeout) as res:
        return res.geturl(),res.read()

def clean_page(raw):
    parser=PageText()
    try: parser.feed(raw.decode("utf-8",errors="replace"))
    except Exception: pass
    text=" ".join(parser.meta+parser.parts)
    return re.sub(r"\s+"," ",html.unescape(text)).strip()

def to_date(raw):
    raw=(raw or "").strip()
    try:
        if re.fullmatch(r"20\d{2}[-/]\d{1,2}[-/]\d{1,2}",raw):
            return dt.date.fromisoformat(raw.replace("/","-"))
        m=re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](20\d{2})",raw)
        if m: return dt.date(int(m.group(3)),int(m.group(2)),int(m.group(1)))
        m=re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\s+(20\d{2})",raw)
        if m: return dt.date(int(m.group(3)),MONTHS[m.group(2).lower()],int(m.group(1)))
    except (ValueError,KeyError): pass
    return None

def event_dates(text,title=""):
    text=html.unescape(re.sub(r"<[^>]+>"," ",text or ""))
    candidates=[]
    for source,allow_title in ((text,False),(title,True)):
        for m in DATE_RE.finditer(source):
            raw=next((x for x in m.groups() if x), "")
            d=to_date(raw)
            if not d: continue
            around=source[max(0,m.start()-100):min(len(source),m.end()+100)]
            if (allow_title and TERMS.search(title)) or EVENT_CUE.search(around):
                if TODAY-dt.timedelta(days=14) <= d <= TODAY+dt.timedelta(days=180):
                    candidates.append(d)
    return sorted(set(candidates))

def batches(values,size=5):
    for i in range(0,len(values),size):
        yield values[i:i+size]

def main():
    registry=json.loads(REGISTRY.read_text(encoding="utf-8"))
    names=sorted({x.get("name","").strip() for x in registry.get("entries",[]) if x.get("name")})
    names=[n for n in names if n]
    socials={}
    if SOCIAL_REGISTRY.exists():
        try:
            socials=json.loads(SOCIAL_REGISTRY.read_text(encoding="utf-8"))
        except Exception: pass
    handles=[x.get("username","").strip() for x in socials.get("sources",[]) if x.get("username")]
    queries=[
        'site:instagram.com (Brunei OR "Brunei Darussalam") (masjid OR surau OR "belia masjid") (ceramah OR tazkirah OR kuliah OR munajat OR majlis)',
        'site:facebook.com (Brunei OR "Brunei Darussalam") (masjid OR surau OR "belia masjid") (ceramah OR tazkirah OR kuliah OR munajat OR majlis)',
        'site:t.me/s/ (Brunei OR "Brunei Darussalam") (masjid OR surau OR ceramah OR tazkirah OR kuliah OR munajat)',
        'site:tiktok.com (Brunei OR "Brunei Darussalam") (masjid OR ceramah OR tazkirah OR kuliah)',
        'site:youtube.com (Brunei OR "Brunei Darussalam") (masjid OR ceramah OR tazkirah OR kuliah OR majlis ilmu)',
        'site:x.com OR site:twitter.com Brunei (masjid OR ceramah OR tazkirah OR kuliah OR munajat)',
    ]
    for group in batches(names,5):
        joined='" OR "'.join(group)
        queries.append(f'("'+joined+f'") (ceramah OR tazkirah OR kuliah OR munajat OR majlis OR program) Brunei')
        queries.append(f'site:facebook.com ("'+joined+f'") (ceramah OR tazkirah OR kuliah OR majlis)')
        queries.append(f'site:instagram.com ("'+joined+f'") (ceramah OR tazkirah OR kuliah OR majlis)')
    if handles:
        queries.append(' OR '.join('site:instagram.com/'+h for h in handles)+' (ceramah OR tazkirah OR kuliah OR munajat OR majlis) Brunei')
    queries.append('site:instagram.com/pdi_kheu OR site:facebook.com/pdi_kheu OR site:tiktok.com/@pdi_kheu (ceramah OR tazkirah OR kuliah OR munajat) Brunei')
    engines=[
        ("Google News","https://news.google.com/rss/search?q={query}&hl=ms&gl=BN&ceid=BN:ms"),
        ("Bing News","https://www.bing.com/news/search?q={query}&format=rss"),
    ]
    found={}
    diagnostics={"queries":len(queries),"feedErrors":0,"itemsSeen":0,"pagesFetched":0,"datedCandidates":0}
    for query in queries:
        for engine,template in engines:
            try:
                _,raw=fetch(template.format(query=urllib.parse.quote(query)))
                root=ET.fromstring(raw)
            except Exception as exc:
                diagnostics["feedErrors"]+=1
                print(engine,"feed unavailable:",str(exc)[:180])
                continue
            for item in root.findall(".//item"):
                diagnostics["itemsSeen"]+=1
                title=html.unescape(item.findtext("title") or "").strip()
                link=(item.findtext("link") or "").strip()
                desc=html.unescape(item.findtext("description") or "").strip()
                if not link or not TERMS.search(title+" "+desc): continue
                final_url=link; page_text=""
                try:
                    final_url,body=fetch(link,timeout=12)
                    page_text=clean_page(body)[:12000]
                    diagnostics["pagesFetched"]+=1
                except Exception: pass
                host=(urllib.parse.urlparse(final_url).hostname or "").lower()
                if not any(host==d or host.endswith("."+d) for d in ALLOWED): continue
                dates=event_dates(title+" "+desc+" "+page_text,title)
                if not dates: continue
                diagnostics["datedCandidates"]+=1
                start=dates[0]
                # Only accept a multi-day range when an explicit end cue follows the start date.
                end=start
                tail=(title+" "+desc+" "+page_text)
                for cue in re.finditer(r"(?:hingga|sehingga|sampai|until|through|to)\s+",tail,re.I):
                    later=event_dates(tail[cue.end():cue.end()+100], "")
                    if later and later[0]>=start:
                        end=later[0]; break
                key=(title.lower(),start.isoformat(),final_url)
                identity=hashlib.sha256("|".join(key).encode()).hexdigest()[:16]
                platform=next((name for domain,name in [("instagram.com","Instagram"),("facebook.com","Facebook"),("t.me","Telegram"),("tiktok.com","TikTok"),("youtube.com","YouTube"),("youtu.be","YouTube"),("x.com","X"),("twitter.com","X")] if host==domain or host.endswith("."+domain)),engine)
                found["|".join(key)]={
                    "id":"public-social-"+identity,"contentType":"event","published":True,
                    "title":title[:220],"eventDate":start.isoformat(),"endDate":end.isoformat(),
                    "venue":"","organiser":"Public social announcement — verify with organiser",
                    "sourceName":platform,"sourceUrl":final_url,
                    "description":re.sub(r"\s+"," ",desc or page_text[:360])[:360],
                    "sourceTier":"public-social-indexed","verificationStatus":"needs-confirmation",
                    "collectedAt":dt.datetime.now(dt.timezone.utc).isoformat()
                }
    payload={
        "schemaVersion":2,"generatedAt":dt.datetime.now(dt.timezone.utc).isoformat(),
        "collector":"MIMBAR public social search-index discovery",
        "events":sorted(found.values(),key=lambda e:(e["eventDate"],e["title"])),
        "status":"active","diagnostics":diagnostics,
        "note":"Search-indexed public posts from Instagram, Facebook, Telegram, TikTok, YouTube and X. Mosque-name searches are generated from MIMBAR's 2026 JHEM-derived directory. Not exhaustive; public platform indexing varies. Event dates are extracted from announcement content, never post publication timestamps. Social candidates require organiser confirmation."
    }
    OUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Discovery diagnostics:",json.dumps(diagnostics))
    print("Wrote",len(found),"dated public social event candidate(s).")

if __name__=="__main__": main()
