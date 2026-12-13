const admin = require("firebase-admin");
const crypto = require("node:crypto");
const { onCall, HttpsError } = require("firebase-functions/v2/https");
const { onSchedule } = require("firebase-functions/v2/scheduler");
const { setGlobalOptions } = require("firebase-functions/v2");

admin.initializeApp();
setGlobalOptions({ region: "asia-southeast1", maxInstances: 10 });
const db = admin.firestore();
const messaging = admin.messaging();
const moraTaqwim = require("./data/mora-taqwim-2026-12.json");

function requireUser(request) {
  if (!request.auth || !request.auth.uid) {
    throw new HttpsError("unauthenticated", "Sign in before managing notification devices.");
  }
  return request.auth.uid;
}
function validAppUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.href : null;
  } catch (_) { return null; }
}
function deviceRef(token) {
  return db.collection("pushDevices").doc(crypto.createHash("sha256").update(token).digest("hex"));
}

exports.registerPushDevice = onCall(async (request) => {
  const uid = requireUser(request);
  const { token, platform, districtOffset, appUrl, timezone } = request.data || {};
  if (typeof token !== "string" || token.length < 40 || token.length > 8192) {
    throw new HttpsError("invalid-argument", "A valid Firebase Messaging token is required.");
  }
  if (!["Android", "iOS", "Desktop", "Other"].includes(platform)) {
    throw new HttpsError("invalid-argument", "Unsupported device platform.");
  }
  const offset = Number(districtOffset);
  if (![0, 1, 3].includes(offset)) {
    throw new HttpsError("invalid-argument", "Select a valid Brunei district.");
  }
  const safeUrl = validAppUrl(appUrl);
  if (!safeUrl) throw new HttpsError("invalid-argument", "The MIMBAR app URL must use HTTPS.");
  const ref = deviceRef(token);
  await ref.set({
    uid, token, platform, districtOffset: offset, appUrl: safeUrl,
    timezone: timezone === "Asia/Brunei" ? timezone : "Asia/Brunei",
    prayerPreferences: ["Subuh", "Zohor", "Asar", "Maghrib", "Isyak"],
    enabled: true, updatedAt: admin.firestore.FieldValue.serverTimestamp()
  }, { merge: true });
  return { registered: true, deviceId: ref.id, platform };
});

exports.sendPushTest = onCall(async (request) => {
  const uid = requireUser(request);
  const cooldownRef = db.collection("pushTestCooldowns").doc(uid);
  const now = Date.now();
  await db.runTransaction(async (tx) => {
    const snap = await tx.get(cooldownRef);
    const last = snap.exists ? Number(snap.get("lastSentAtMs") || 0) : 0;
    if (now - last < 30000) throw new HttpsError("resource-exhausted", "Please wait 30 seconds before sending another test.");
    tx.set(cooldownRef, { lastSentAtMs: now, updatedAt: admin.firestore.FieldValue.serverTimestamp() });
  });
  const snap = await db.collection("pushDevices").where("uid", "==", uid).where("enabled", "==", true).get();
  if (snap.empty) throw new HttpsError("failed-precondition", "No registered device was found. Enable notifications on this phone first.");
  const results = await Promise.all(snap.docs.map(async (doc) => {
    const device = doc.data();
    try {
      await messaging.send({
        token: device.token,
        data: {
          title: "MIMBAR remote test",
          body: "Success — this alert was sent through Firebase Cloud Messaging.",
          url: device.appUrl || "https://example.invalid/",
          tag: "mimbar-remote-test"
        },
        webpush: {
          headers: { TTL: "300", Urgency: "high" },
          fcmOptions: { link: device.appUrl }
        }
      });
      return true;
    } catch (error) {
      if (["messaging/registration-token-not-registered", "messaging/invalid-registration-token"].includes(error.code)) {
        await doc.ref.update({ enabled: false, disabledReason: error.code, updatedAt: admin.firestore.FieldValue.serverTimestamp() });
      }
      console.error("MIMBAR push test failed for device", doc.id, error.code || error.message);
      return false;
    }
  }));
  const sent = results.filter(Boolean).length;
  if (!sent) throw new HttpsError("internal", "Firebase could not deliver the test to any registered device. Check the device permission and FCM configuration.");
  return { sent, failed: results.length - sent };
});

exports.disablePushDevice = onCall(async (request) => {
  const uid = requireUser(request);
  const id = request.data && request.data.deviceId;
  if (typeof id !== "string" || !/^[a-f0-9]{64}$/.test(id)) {
    throw new HttpsError("invalid-argument", "Invalid device registration.");
  }
  const ref = db.collection("pushDevices").doc(id);
  const snap = await ref.get();
  if (!snap.exists || snap.get("uid") !== uid) return { disabled: true };
  await ref.update({ enabled: false, updatedAt: admin.firestore.FieldValue.serverTimestamp() });
  return { disabled: true };
});

function bruneiClock(date = new Date()) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Brunei", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23"
  }).formatToParts(date);
  const p = Object.fromEntries(parts.map(x => [x.type, x.value]));
  return { day: p.year + "-" + p.month + "-" + p.day, minute: p.hour + ":" + p.minute };
}
function adjustedTime(raw, offset, prayer) {
  if (!/^\d{1,2}:\d{2}$/.test(String(raw || ""))) return null;
  let [hour, minute] = raw.split(":").map(Number);
  if (["Asar", "Maghrib", "Isyak"].includes(prayer) && hour > 0 && hour < 12) hour += 12;
  const total = (hour * 60 + minute + offset) % 1440;
  return String(Math.floor(total / 60)).padStart(2, "0") + ":" + String(total % 60).padStart(2, "0");
}

exports.sendPrayerReminders = onSchedule({
  schedule: "every 1 minutes",
  timeZone: "Asia/Brunei",
  maxInstances: 1,
  timeoutSeconds: 120
}, async () => {
  const clock = bruneiClock();
  const row = moraTaqwim.days[clock.day];
  if (!row) {
    console.info("No official MORA prayer-time row loaded for", clock.day, "- no reminder sent.");
    return;
  }
  const devices = await db.collection("pushDevices").where("enabled", "==", true).get();
  if (devices.empty) return;
  const prayers = ["Subuh", "Zohor", "Asar", "Maghrib", "Isyak"];
  for (const deviceDoc of devices.docs) {
    const device = deviceDoc.data();
    const offset = [0, 1, 3].includes(Number(device.districtOffset)) ? Number(device.districtOffset) : 0;
    const preferences = Array.isArray(device.prayerPreferences) ? device.prayerPreferences : prayers;
    for (const prayer of prayers) {
      if (!preferences.includes(prayer) || adjustedTime(row[prayer], offset, prayer) !== clock.minute) continue;
      const logId = [clock.day, prayer, deviceDoc.id].join("_");
      const logRef = db.collection("prayerNotificationLog").doc(logId);
      const acquired = await db.runTransaction(async (tx) => {
        const existing = await tx.get(logRef);
        if (existing.exists) return false;
        tx.create(logRef, { status: "sending", prayer, date: clock.day, deviceId: deviceDoc.id, createdAt: admin.firestore.FieldValue.serverTimestamp() });
        return true;
      });
      if (!acquired) continue;
      try {
        await messaging.send({
          token: device.token,
          data: {
            title: "Waktu " + prayer,
            body: "Sudah masuk waktu solat " + prayer + ".",
            url: device.appUrl || "https://example.invalid/",
            tag: "mimbar-prayer-" + clock.day + "-" + prayer
          },
          webpush: {
            headers: { TTL: "3600", Urgency: "high" },
            fcmOptions: { link: device.appUrl }
          }
        });
        await logRef.update({ status: "sent", sentAt: admin.firestore.FieldValue.serverTimestamp() });
        console.info("Prayer reminder sent:", clock.day, prayer, deviceDoc.id);
      } catch (error) {
        await logRef.update({ status: "failed", errorCode: error.code || "unknown", failedAt: admin.firestore.FieldValue.serverTimestamp() });
        if (["messaging/registration-token-not-registered", "messaging/invalid-registration-token"].includes(error.code)) {
          await deviceDoc.ref.update({ enabled: false, disabledReason: error.code });
        }
        console.error("Prayer reminder failed:", clock.day, prayer, deviceDoc.id, error.code || error.message);
      }
    }
  }
});
