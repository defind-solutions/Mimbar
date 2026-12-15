import { initializeApp, cert } from "firebase-admin/app";
import { getFirestore, FieldValue, Timestamp } from "firebase-admin/firestore";
import { getMessaging } from "firebase-admin/messaging";
import { readFile } from "node:fs/promises";

const projectId = process.env.FIREBASE_PROJECT_ID || "mimbar-6c060";
const serviceAccountRaw = process.env.FIREBASE_SERVICE_ACCOUNT;
if (!serviceAccountRaw) throw new Error("Missing FIREBASE_SERVICE_ACCOUNT GitHub Actions secret.");
const serviceAccount = JSON.parse(serviceAccountRaw);
initializeApp({ credential: cert(serviceAccount), projectId });
const db = getFirestore();
const messaging = getMessaging();
const timetable = JSON.parse(await readFile(new URL("../functions/data/mora-taqwim-2026-12.json", import.meta.url), "utf8"));
const PRAYERS = ["Subuh", "Zohor", "Asar", "Maghrib", "Isyak"];
const APP_FALLBACK = "https://defind-solutions.github.io/Mimbar/";

function bruneiNowParts(date = new Date()) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Brunei", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23"
  }).formatToParts(date);
  const p = Object.fromEntries(parts.map(x => [x.type, x.value]));
  return { day: `${p.year}-${p.month}-${p.day}`, minute: `${p.hour}:${p.minute}` };
}
function parseBruneiMinute(day, minute) {
  const [y, m, d] = day.split("-").map(Number);
  const [hh, mm] = minute.split(":").map(Number);
  return new Date(Date.UTC(y, m - 1, d, hh - 8, mm));
}
function prayerMinute(raw, offset, prayer) {
  if (!/^\d{1,2}:\d{2}$/.test(String(raw || ""))) return null;
  let [hour, minute] = raw.split(":").map(Number);
  if (["Asar", "Maghrib", "Isyak"].includes(prayer) && hour > 0 && hour < 12) hour += 12;
  const total = (hour * 60 + minute + offset) % 1440;
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}
function deviceOffset(device) {
  return [0, 1, 3].includes(Number(device.districtOffset)) ? Number(device.districtOffset) : 0;
}
function isInvalidToken(error) {
  return ["messaging/registration-token-not-registered", "messaging/invalid-registration-token"].includes(error?.code);
}
async function sendToDevice(device, title, body, tag) {
  return messaging.send({
    token: device.token,
    data: { title, body, url: device.appUrl || APP_FALLBACK, tag, icon: new URL("./icon-192.png?v=130", device.appUrl || APP_FALLBACK).href },
    webpush: {
      headers: { TTL: "3600", Urgency: "high" },
      fcmOptions: { link: device.appUrl || APP_FALLBACK }
    }
  });
}
async function processTests() {
  const pending = await db.collection("pushTestRequests").where("status", "==", "pending").limit(50).get();
  for (const requestDoc of pending.docs) {
    const request = requestDoc.data();
    const deviceRef = db.collection("pushDevices").doc(String(request.deviceId || ""));
    try {
      const deviceSnap = await deviceRef.get();
      if (!deviceSnap.exists) throw new Error("Registered device not found.");
      const device = deviceSnap.data();
      if (!device.enabled || device.uid !== request.uid) throw new Error("This device is not enabled for this account.");
      await sendToDevice(device, "MIMBAR remote test", "Success — this alert was sent through Firebase Cloud Messaging.", "mimbar-remote-test-" + requestDoc.id);
      await requestDoc.ref.update({ status: "sent", sentAt: FieldValue.serverTimestamp(), result: "FCM accepted the message." });
      console.log("Remote test sent to", device.platform || "device", requestDoc.id);
    } catch (error) {
      if (isInvalidToken(error)) await deviceRef.update({ enabled: false, disabledReason: error.code });
      await requestDoc.ref.update({ status: "failed", error: error.message || error.code || "Unknown error", finishedAt: FieldValue.serverTimestamp() });
      console.error("Remote test failed", requestDoc.id, error.code || error.message);
    }
  }
}
async function processPrayerReminders() {
  const now = new Date();
  const clock = bruneiNowParts(now);
  const stateRef = db.collection("mimbarSystem").doc("pushScheduler");
  const stateSnap = await stateRef.get();
  const cursor = stateSnap.exists && stateSnap.get("lastCheckedAt")?.toDate
    ? stateSnap.get("lastCheckedAt").toDate()
    : new Date(now.getTime() - 6 * 60 * 1000);
  const devicesSnap = await db.collection("pushDevices").where("enabled", "==", true).get();
  let sent = 0, skipped = 0, failed = 0;

  if (devicesSnap.empty) {
    await stateRef.set({ lastCheckedAt: Timestamp.fromDate(now), updatedAt: FieldValue.serverTimestamp() }, { merge: true });
    console.log("No enabled devices.");
    return;
  }

  const day = clock.day;
  const row = timetable.days[day];
  if (!row) {
    await stateRef.set({ lastCheckedAt: Timestamp.fromDate(now), updatedAt: FieldValue.serverTimestamp() }, { merge: true });
    console.log("No official MORA timetable row for", day, "— prayer notifications skipped.");
    return;
  }

  for (const deviceDoc of devicesSnap.docs) {
    const device = deviceDoc.data();
    const offset = deviceOffset(device);
    const preferences = Array.isArray(device.prayerPreferences) ? device.prayerPreferences : PRAYERS;
    for (const prayer of PRAYERS) {
      if (!preferences.includes(prayer)) continue;
      const minute = prayerMinute(row[prayer], offset, prayer);
      if (!minute) continue;
      const dueAt = parseBruneiMinute(day, minute);
      if (!(dueAt > cursor && dueAt <= now)) continue;
      // GitHub-hosted cron is best-effort. Send only within a short grace window;
      // a reminder arriving an hour late is worse than recording it as missed.
      const latenessMs = now.getTime() - dueAt.getTime();
      const maxLatenessMs = 12 * 60 * 1000;
      if (latenessMs > maxLatenessMs) {
        const staleId = [day, prayer, deviceDoc.id].join("_");
        const staleRef = db.collection("prayerNotificationLog").doc(staleId);
        await db.runTransaction(async tx => {
          const existing = await tx.get(staleRef);
          if (!existing.exists) tx.create(staleRef, {
            status: "missed", prayer, date: day, deviceId: deviceDoc.id,
            scheduledAt: Timestamp.fromDate(dueAt), missedAt: FieldValue.serverTimestamp(),
            reason: "Scheduler ran outside the 12-minute delivery window."
          });
        });
        skipped++;
        console.warn("Prayer alert skipped as too late:", day, prayer, "lateness minutes:", Math.round(latenessMs / 60000));
        continue;
      }
      const logId = [day, prayer, deviceDoc.id].join("_");
      const logRef = db.collection("prayerNotificationLog").doc(logId);
      const acquired = await db.runTransaction(async tx => {
        const existing = await tx.get(logRef);
        if (existing.exists) return false;
        tx.create(logRef, {
          status: "sending", prayer, date: day, deviceId: deviceDoc.id,
          scheduledAt: Timestamp.fromDate(dueAt),
          createdAt: FieldValue.serverTimestamp()
        });
        return true;
      });
      if (!acquired) { skipped++; continue; }
      try {
        const englishNames = { Subuh: "Fajr", Zohor: "Dhuhr", Asar: "Asr", Maghrib: "Maghrib", Isyak: "Isha" };
        const prayerName = device.language === "ms" ? prayer : englishNames[prayer];
        const hour24 = Number(minute.split(":")[0]);
        const hour12 = hour24 % 12 || 12;
        const suffix = hour24 >= 12 ? (device.language === "ms" ? "petang" : "pm") : (device.language === "ms" ? "pagi" : "am");
        const displayTime = hour12 + ":" + minute.split(":")[1] + " " + suffix;
        const district = ({ 0: "Brunei-Muara / Temburong", 1: "Tutong", 3: "Belait" })[offset];
        const title = device.language === "ms" ? "Peringatan Azan " + prayerName + " 🕌" : prayerName + " prayer time 🕌";
        const body = device.language === "ms"
          ? "Waktu Solat " + prayerName + " telah masuk pada " + displayTime + ". Daerah " + district + "."
          : "It is now time for " + prayerName + " prayer at " + displayTime + ". " + district + " district.";
        await sendToDevice(device, title, body, "mimbar-prayer-" + day + "-" + prayer);
        await logRef.update({ status: "sent", sentAt: FieldValue.serverTimestamp() });
        sent++;
        console.log("Prayer alert sent:", day, prayer, deviceDoc.id);
      } catch (error) {
        await logRef.update({ status: "failed", errorCode: error.code || "unknown", failedAt: FieldValue.serverTimestamp() });
        if (isInvalidToken(error)) await deviceDoc.ref.update({ enabled: false, disabledReason: error.code });
        failed++;
        console.error("Prayer alert failed:", day, prayer, deviceDoc.id, error.code || error.message);
      }
    }
  }
  await stateRef.set({ lastCheckedAt: Timestamp.fromDate(now), updatedAt: FieldValue.serverTimestamp() }, { merge: true });
  console.log(JSON.stringify({ day, currentMinute: clock.minute, devices: devicesSnap.size, sent, skipped, failed }));
}

await processTests();
await processPrayerReminders();
