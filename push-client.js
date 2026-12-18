import { initializeApp, getApp, getApps } from "https://www.gstatic.com/firebasejs/11.10.0/firebase-app.js";
import { getAuth, signInAnonymously } from "https://www.gstatic.com/firebasejs/11.10.0/firebase-auth.js";
import { getFirestore, doc, setDoc, addDoc, collection, getDoc, serverTimestamp } from "https://www.gstatic.com/firebasejs/11.10.0/firebase-firestore.js";
import { getMessaging, getToken, deleteToken, isSupported, onMessage } from "https://www.gstatic.com/firebasejs/11.10.0/firebase-messaging.js";

const firebaseConfig = {
  apiKey: "AIzaSyBuv2QA2MUUsxdevgVN7Ln6LTNHl8rQhiY",
  authDomain: "mimbar-6c060.firebaseapp.com",
  projectId: "mimbar-6c060",
  storageBucket: "mimbar-6c060.firebasestorage.app",
  messagingSenderId: "651543083972",
  appId: "1:651543083972:web:744d52fdc6458e11274291",
  measurementId: "G-ELLGB21C33"
};
const DEVICE_KEY = "mimbarRemotePushDeviceId";
const PREF_KEY = "mimbarPrayerPreferences";
const PRAYERS = ["Subuh", "Zohor", "Asar", "Maghrib", "Isyak"];
function selectedLanguage() { return localStorage.getItem("mimbarLanguage") === "ms" ? "ms" : "en"; }
const state = { configured: false, status: "Loading remote notification setup…", busy: false };
function showStatus(message) {
  state.status = message;
  ["mimbarNotifRemoteStatus", "mimbarFallbackStatus"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.textContent = message;
  });
}
function preferences() {
  try {
    const saved = JSON.parse(localStorage.getItem(PREF_KEY) || "null");
    if (Array.isArray(saved)) return PRAYERS.filter(p => saved.includes(p));
  } catch (_) {}
  return [...PRAYERS];
}
function saveLocalPreferences(value) {
  const selected = PRAYERS.filter(p => value.includes(p));
  localStorage.setItem(PREF_KEY, JSON.stringify(selected));
  return selected;
}
let config = null, app = null, auth = null, messaging = null, db = null;
async function ensureUser() {
  if (!auth.currentUser) await signInAnonymously(auth);
  return auth.currentUser;
}
async function getDeviceToken() {
  if (!("serviceWorker" in navigator)) throw new Error("This browser has no service-worker support.");
  const registration = await Promise.race([
    navigator.serviceWorker.ready,
    new Promise((_, reject) => setTimeout(() => reject(new Error("MIMBAR background worker did not become ready. Close and reopen the installed app, then retry.")), 12000))
  ]);
  const token = await Promise.race([
    getToken(messaging, { vapidKey: config.vapidPublicKey, serviceWorkerRegistration: registration }),
    new Promise((_, reject) => setTimeout(() => reject(new Error("Firebase token request timed out. Check your connection and Android notification settings.")), 15000))
  ]);
  return token;
}
function platformName() {
  const ua = (navigator.userAgent || "").toLowerCase();
  return /iphone|ipad|ipod/.test(ua) ? "iOS" : /android/.test(ua) ? "Android" : /windows|macintosh|linux/.test(ua) ? "Desktop" : "Other";
}
async function tokenId(token) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token));
  return [...new Uint8Array(digest)].map(x => x.toString(16).padStart(2, "0")).join("");
}
async function devicePayload(token, enabled = true) {
  const districtOffset = Number(document.getElementById("mdDistrict")?.value || 0);
  return {
    uid: auth.currentUser.uid,
    token,
    platform: platformName(),
    districtOffset: [0, 1, 3].includes(districtOffset) ? districtOffset : 0,
    appUrl: new URL("./", location.href).href,
    timezone: "Asia/Brunei",
    language: selectedLanguage(),
    prayerPreferences: preferences(),
    enabled,
    updatedAt: serverTimestamp()
  };
}
async function setup() {
  const response = await fetch("./push-config.json", { cache: "no-store" });
  if (!response.ok) throw new Error("Could not load MIMBAR push configuration.");
  config = await response.json();
  state.configured = typeof config.vapidPublicKey === "string" && config.vapidPublicKey.length > 30;
  app = getApps().length ? getApp() : initializeApp(firebaseConfig);
  auth = getAuth(app);
  db = getFirestore(app);
  if (typeof auth.authStateReady === "function") await auth.authStateReady();
  await ensureUser();
  if (!state.configured) {
    showStatus("Remote push is waiting for the Firebase Web Push public key.");
    return;
  }
  if (!(await isSupported())) {
    showStatus("This browser or installed app does not support Firebase Web Push.");
    state.configured = false;
    return;
  }
  messaging = getMessaging(app);
  onMessage(messaging, payload => {
    const data = payload.data || {};
    navigator.serviceWorker.ready.then(reg => reg.showNotification(data.title || "MIMBAR", {
      body: data.body || "A MIMBAR reminder is ready.", icon: "./icon-192.png?v=130",
      badge: "./icon-192.png?v=130", tag: data.tag || "mimbar-foreground-push", silent: false,
      data: { url: data.url || "./" }
    })).catch(error => console.error("MIMBAR foreground notification:", error));
  });
  if (localStorage.getItem(DEVICE_KEY) && Notification.permission === "granted") {
    syncPreferences().catch(error => console.warn("Could not refresh registered device language/preferences:", error));
  }
  showStatus("Firebase push is configured. Enable this phone to register it.");
}
async function register() {
  if (!state.configured) throw new Error("Firebase Web Push is not configured.");
  if (!("Notification" in window) || Notification.permission !== "granted") throw new Error("Allow notifications on this phone first.");
  if (state.busy) throw new Error("Please wait for the current notification setup to finish.");
  state.busy = true;
  let stage = "checking Firebase sign-in";
  try {
    showStatus("Preparing notification registration…");
    await ensureUser();
    stage = "requesting the phone's push token";
    showStatus("Connecting this phone to notification service…");
    let token = await getDeviceToken();
    if (!token) throw new Error("Firebase did not return a push token for this device.");
    stage = "saving this phone's registration in Firestore";
    let id = await tokenId(token);
    try {
      await setDoc(doc(db, "pushDevices", id), await devicePayload(token, true), { merge: true });
    } catch (writeError) {
      // A previous install can leave the token-hash document owned by a
      // different anonymous UID. Do not overwrite that private record. Create
      // a fresh random document ID for this installation while keeping the
      // valid FCM token unchanged.
      const permissionDenied = writeError?.code === "permission-denied"
        || /Missing or insufficient permissions/i.test(writeError?.message || "");
      if (!permissionDenied) throw writeError;
      showStatus("Creating a fresh private registration for this phone…");
      const freshIdBytes = crypto.getRandomValues(new Uint8Array(32));
      id = [...freshIdBytes].map(byte => byte.toString(16).padStart(2, "0")).join("");
      await setDoc(doc(db, "pushDevices", id), await devicePayload(token, true));
    }
    localStorage.setItem(DEVICE_KEY, id);
    localStorage.setItem("mimbarPrayerNotificationsEnabled", "true");
    showStatus("This " + platformName() + " device is registered. Prayer alerts are ready.");
    return { registered: true, deviceId: id };
  } catch (error) {
    const code = error && error.code ? String(error.code) : "";
    console.error("MIMBAR registration failed at: " + stage, error);
    if (code === "permission-denied" || /Missing or insufficient permissions/i.test(error.message || "")) {
      throw new Error("Firestore denied " + stage + " (" + code + "). The rules are published, so this is likely a device-record ownership or authentication mismatch. Please retry once; if it persists, send this exact error to support.");
    }
    if (code) throw new Error("Could not complete " + stage + " (" + code + "): " + (error.message || "Please try again."));
    throw new Error("Could not complete " + stage + ": " + (error.message || "Please try again."));
  } finally { state.busy = false; }
}
async function syncPreferences() {
  const id = localStorage.getItem(DEVICE_KEY);
  if (!id || !state.configured || Notification.permission !== "granted") return { savedLocally: true };
  await ensureUser();
  const token = await getDeviceToken();
  if (!token) throw new Error("Could not refresh this device's Firebase token.");
  const actualId = await tokenId(token);
  await setDoc(doc(db, "pushDevices", actualId), await devicePayload(token, true), { merge: true });
  localStorage.setItem(DEVICE_KEY, actualId);
  return { saved: true };
}
async function setPrayerPreferences(value) {
  const selected = saveLocalPreferences(value);
  await syncPreferences();
  showStatus("Prayer preferences saved: " + (selected.length ? selected.join(", ") : "all prayer alerts muted") + ".");
  return selected;
}
async function sendTest() {
  if (!state.configured) throw new Error("Firebase remote push is not configured.");
  if (Notification.permission !== "granted") throw new Error("Allow notifications on this phone first.");
  if (!localStorage.getItem(DEVICE_KEY)) await register();
  await ensureUser();
  const requestRef = await addDoc(collection(db, "pushTestRequests"), {
    uid: auth.currentUser.uid,
    deviceId: localStorage.getItem(DEVICE_KEY),
    status: "pending",
    createdAt: serverTimestamp()
  });
  showStatus("Remote test queued. Waiting for the next free scheduler run…");
  const deadline = Date.now() + 6 * 60 * 1000;
  while (Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, 5000));
    const snap = await getDoc(requestRef);
    if (!snap.exists()) continue;
    const result = snap.data();
    if (result.status === "sent") {
      showStatus("Remote test sent successfully through Firebase Cloud Messaging.");
      return { sent: 1, failed: 0 };
    }
    if (result.status === "failed") {
      const reason = result.error || "Firebase could not send the test.";
      showStatus("Remote test failed: " + reason);
      throw new Error(reason);
    }
  }
  showStatus("Test is still queued. The free scheduler may be delayed; check again shortly.");
  return { queued: true };
}
async function disable() {
  const id = localStorage.getItem(DEVICE_KEY);
  if (id && messaging) {
    try {
      await ensureUser();
      const token = await getDeviceToken();
      if (token) await setDoc(doc(db, "pushDevices", id), await devicePayload(token, false), { merge: true });
    } catch (error) { console.warn("Could not update remote device state:", error); }
  }
  if (messaging) { try { await deleteToken(messaging); } catch (_) {} }
  localStorage.removeItem(DEVICE_KEY);
  localStorage.setItem("mimbarPrayerNotificationsEnabled", "false");
  showStatus("Remote notifications are disabled on this device.");
}
window.MIMBAR_REMOTE_PUSH = {
  get configured() { return state.configured; },
  get status() { return state.status; },
  get preferences() { return preferences(); },
  register,
  test: sendTest,
  disable,
  setPrayerPreferences,
  refreshStatus: () => state.status
};
setup().catch(error => {
  console.error("MIMBAR remote push setup:", error);
  showStatus("Remote push setup error: " + (error.message || "unknown error"));
});
