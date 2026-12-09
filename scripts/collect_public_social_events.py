#!/usr/bin/env python3
"""Discover explicitly dated Brunei mosque/Islamic events from public search-indexed social posts.
Does not bypass logins, access controls, or platform restrictions. Post dates are never event dates.
"""
import datetime as dt, hashlib, json, re, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from html import unescape
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"public-social-events.json"
TODAY=dt.datetime.now(dt.timezone.utc).date()
TERMS=re.compile(r"ceramah|tazkirah|kuliah|majlis ilmu|munajat|masjid|surau|balai ibadat|forum perdana|pengajian|daurah|kuliah maghrib|kuliah subuh",re.I)
MONTHS={"januari":1,"january":1,"februari":2,"february":2,"mac":3,"march":3,"april":4,"mei":5,"may":5,"jun":6,"june":6,"julai":7,"july":7,"ogos":8,"august":8,"september":9,"oktober":10,"october":10,"november":11,"disember":12,"december":12}
PATS=[re.compile(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b"),re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b"),re.compile(r"\b(\d{1,2})\s+(Januari|January|Februari|February|Mac|March|April|Mei|May|Jun|June|Julai|July|Ogos|August|September|Oktober|October|November|Disember|December)\s+(20\d{2})\b",re.I)]
def event_date(text):
 s=unescape(re.sub(r"<[^>]+>"," ",text or ""))
 for p in PATS:
  for m in p.finditer(s):
   try:
    if p is PATS[0]: y,mo,d=map(int,m.groups())
    elif p is PATS[1]: d,mo,y=map(int,m.groups())
    else: d,mon,y=m.groups(); d=int(d); y=int(y); mo=MONTHS[mon.lower()]
    x=dt.date(y,mo,d)
    if TODAY <= x <= TODAY+dt.timedelta(days=180): return x.isoformat()
   except (ValueError,KeyError): pass
 return None
def fetch(url):
 req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 MIMBAR public event discovery"})
 with urllib.request.urlopen(req,timeout=12) as r:return r.read()
queries=[
 'site:instagram.com (Brunei OR Brunei Darussalam) (masjid OR surau) (ceramah OR tazkirah OR kuliah OR majlis ilmu)',
 'site:facebook.com (Brunei OR Brunei Darussalam) (masjid OR surau) (ceramah OR tazkirah OR kuliah OR majlis ilmu)',
 'site:t.me/s/ (Brunei OR Brunei Darussalam) (masjid OR surau) (ceramah OR tazkirah OR kuliah OR munajat)',
 'site:instagram.com/beliamasjidsenegara.bn OR site:instagram.com/official_moas OR site:instagram.com/masjidbengkurong OR site:instagram.com/beliamasjidashshaliheen OR site:instagram.com/masjid_rashidah_s.bolkiah (ceramah OR tazkirah OR kuliah OR majlis)',
 'site:facebook.com/pdi_kheu OR site:instagram.com/pdi_kheu (ceramah OR tazkirah OR kuliah OR munajat) Brunei',
]
allowed=("instagram.com","facebook.com","t.me")
found={}
for q in queries:
 url="https://news.google.com/rss/search?q="+urllib.parse.quote(q)+"&hl=ms&gl=BN&ceid=BN:ms"
 try: root=ET.fromstring(fetch(url))
 except Exception as e: print("Search feed unavailable",str(e)); continue
 for item in root.findall(".//item"):
  title=unescape(item.findtext("title") or "").strip()
  link=(item.findtext("link") or "").strip()
  desc=unescape(item.findtext("description") or "").strip()
  blob=title+" "+desc
  if not link or not TERMS.search(blob): continue
  try:
   req=urllib.request.Request(link,headers={"User-Agent":"Mozilla/5.0"})
   with urllib.request.urlopen(req,timeout=10) as r: final=r.geturl()
  except Exception: final=link
  host=(urllib.parse.urlparse(final).hostname or "").lower()
  if not any(host==h or host.endswith("."+h) for h in allowed): continue
  date=event_date(blob)
  if not date: continue
  key=(title.lower(),date,final)
  ident=hashlib.sha256("|".join(key).encode()).hexdigest()[:16]
  platform="telegram" if host=="t.me" else ("instagram" if "instagram" in host else "facebook")
  found["|".join(key)]={"id":"public-social-"+ident,"contentType":"event","published":True,"title":title[:220],"eventDate":date,"venue":"","organiser":"Public social source — verify with organiser","sourceName":platform,"sourceUrl":final,"description":re.sub(r"\\s+"," ",desc)[:360],"sourceTier":"public-social-indexed","verificationStatus":"needs-confirmation","collectedAt":dt.datetime.now(dt.timezone.utc).isoformat()}
payload={"schemaVersion":1,"generatedAt":dt.datetime.now(dt.timezone.utc).isoformat(),"collector":"MIMBAR public social search-index discovery","events":sorted(found.values(),key=lambda e:(e["eventDate"],e["title"])),"status":"active","note":"Search-indexed public posts only; platform access controls are respected. Explicit future event date required. Verify venue/time with organiser."}
OUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("Wrote",len(payload["events"]),"dated public social event(s)")
