import { mkdir, writeFile } from "node:fs/promises";

const PROJECT = "mimbar-6c060";
const TZ = "Asia/Brunei";
const BASE = `https://firestore.googleapis.com/v1/projects/${PROJECT}/databases/(default)/documents/publicContent`;
const PRAYERS = ["Subuh", "Syuruk", "Zohor", "Asar", "Maghrib", "Isyak"];
const NEXT_ORDER = ["Subuh", "Zohor", "Asar", "Maghrib", "Isyak"];
const ROOT = "https://defind-solutions.github.io/Mimbar/";

function bruneiDate(now = new Date()) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit"
  }).formatToParts(now);
  const get = (type) => parts.find((p) => p.type === type)?.value;
  return `${get("year")}-${get("month")}-${get("day")}`;
}

function decodeValue(v) {
  if (!v || typeof v !== "object") return v ?? null;
  if ("stringValue" in v) return v.stringValue;
  if ("integerValue" in v) return Number(v.integerValue);
  if ("doubleValue" in v) return Number(v.doubleValue);
  if ("booleanValue" in v) return v.booleanValue;
  if ("timestampValue" in v) return v.timestampValue;
  if ("nullValue" in v) return null;
  if ("arrayValue" in v) return (v.arrayValue.values || []).map(decodeValue);
  if ("mapValue" in v) return decodeFields(v.mapValue.fields || {});
  return null;
}
function decodeFields(fields = {}) {
  return Object.fromEntries(Object.entries(fields).map(([k, v]) => [k, decodeValue(v)]));
}
async function readPublicContent() {
  const records = [];
  let pageToken = "";
  for (let page = 0; page < 10; page++) {
    const url = new URL(BASE);
    url.searchParams.set("pageSize", "100");
    if (pageToken) url.searchParams.set("pageToken", pageToken);
    const response = await fetch(url, { headers: { accept: "application/json" } });
    if (!response.ok) throw new Error(`Firestore public read failed: HTTP ${response.status}`);
    const body = await response.json();
    for (const doc of body.documents || []) {
      records.push({ id: doc.name?.split("/").pop(), ...decodeFields(doc.fields) });
    }
    pageToken = body.nextPageToken || "";
    if (!pageToken) break;
  }
  return records;
}
function isMoraVerified(row) {
  const source = [row.source, row.sourceName, row.issuer, row.publisher].filter(Boolean).join(" ");
  const url = String(row.sourceUrl || row.sourceURL || row.url || "");
  return /\bMORA\b|Kementerian Hal Ehwal Ugama|Jabatan Hal Ehwal Masjid/i.test(source)
    || /(^|\.)mora\.gov\.bn\//i.test(url.replace(/^https?:\/\//i, ""));
}
function prayerEpoch(date, time) {
  if (!/^\d{1,2}:\d{2}$/.test(String(time || ""))) return null;
  const [hour, minute] = String(time).split(":").map(Number);
  if (hour > 23 || minute > 59) return null;
  // Brunei is UTC+08:00; construct an unambiguous instant.
  return Date.parse(`${date}T${String(hour).padStart(2,"0")}:${String(minute).padStart(2,"0")}:00+08:00`) / 1000;
}
function makeState(records, now = new Date()) {
  const today = bruneiDate(now);
  const tomorrowDate = new Date(Date.parse(today + "T00:00:00+08:00") + 86400000);
  const tomorrow = bruneiDate(tomorrowDate);
  const official = records.find((r) =>
    r.contentType === "prayer-times" && r.date === today &&
    r.district === "Brunei-Muara" && r.published !== false &&
    r.prayers && isMoraVerified(r)
  );
  const nextOfficial = records.find((r) =>
    r.contentType === "prayer-times" && r.date === tomorrow &&
    r.district === "Brunei-Muara" && r.published !== false &&
    r.prayers && isMoraVerified(r)
  );
  const times = Object.fromEntries(PRAYERS.map((p) => [p, official?.prayers?.[p] || null]));
  let next = null;
  if (official) {
    for (const name of NEXT_ORDER) {
      const epoch = prayerEpoch(today, times[name]);
      if (epoch && epoch > now.getTime() / 1000) {
        next = { name, time: times[name], epochSeconds: epoch };
        break;
      }
    }
  }
  if (!next && nextOfficial?.prayers?.Subuh) {
    const epoch = prayerEpoch(tomorrow, nextOfficial.prayers.Subuh);
    if (epoch) next = { name: "Subuh", time: nextOfficial.prayers.Subuh, epochSeconds: epoch };
  }
  const available = Boolean(official && PRAYERS.every((p) => /^\d{1,2}:\d{2}$/.test(String(times[p] || ""))));
  return {
    schemaVersion: 1,
    locale: "ms",
    timezone: TZ,
    updatedAt: now.toISOString(),
    date: { gregorian: today, hijri: null },
    prayer: {
      date: today,
      district: "Brunei-Muara",
      source: official ? (official.source || official.sourceName || "Official MORA Taqwim") : null,
      sourceUrl: official?.sourceUrl || official?.sourceURL || null,
      verified: available,
      times: available ? times : Object.fromEntries(PRAYERS.map((p) => [p, null])),
      next: available ? next : null,
      status: available ? "available" : "unavailable"
    },
    shortcuts: [
      { id: "qibla", label: "Kiblat", deepLink: ROOT + "#qibla" },
      { id: "radio", label: "Radio Quran", deepLink: ROOT + "#radio" },
      { id: "mosque", label: "Masjid berhampiran", deepLink: ROOT + "#mosque" },
      { id: "live", label: "Khutbah Langsung", deepLink: ROOT + "#live" },
      { id: "checker", label: "Semak Hadis & Quran", deepLink: ROOT + "#checker" },
      { id: "events", label: "Program masjid", deepLink: ROOT + "#events" },
      { id: "library", label: "Perpustakaan", deepLink: ROOT + "#library" }
    ]
  };
}

const records = await readPublicContent();
const state = makeState(records);
const output = new URL("../data/widget-state.json", import.meta.url);\nawait mkdir(new URL("../data/", import.meta.url), { recursive: true });\nawait writeFile(output, JSON.stringify(state, null, 2) + "\n");
console.log(JSON.stringify({ records: records.length, date: state.prayer.date, status: state.prayer.status, verified: state.prayer.verified }));
