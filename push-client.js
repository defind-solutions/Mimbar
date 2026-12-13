import { initializeApp, getApp, getApps } from "https://www.gstatic.com/firebasejs/11.10.0/firebase-app.js";
import { getAuth, signInAnonymously } from "https://www.gstatic.com/firebasejs/11.10.0/firebase-auth.js";
import { getFunctions, httpsCallable } from "https://www.gstatic.com/firebasejs/11.10.0/firebase-functions.js";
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
const state = { configured: false, status: "Loading remote notification setup…", busy: false };
function showStatus(message) {
  state.status = message;
  const el = document.getElementById("mimbarNotifRemoteStatus");
  if (el) el.textContent = message;
}
let config = null, app = null, auth = null, messaging = null, functions = null;
async function setup() {
  const response = await fetch("./push-config.json", { cache: "no-store" });
  if (!response.ok) throw new Error("Could not load MIMBAR push configuration.");
  config = await response.json();
  state.configured = typeof config.vapidPublicKey === "string" && config.vapidPublicKey.length > 30;
  app = getApps().length ? getApp() : initializeApp(firebaseConfig);
  auth = getAuth(app);
  if (typeof auth.authStateReady === "function") await auth.authStateReady();
  if (!auth.currentUser) await signInAnonymously(auth);
  functions = getFunctions(app, config.functionRegion || "asia-southeast1");
  if (!state.configured) {
    showStatus("Remote push is prepared but waiting for the Firebase Web Push public key.");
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
      badge: "./icon-192.png?v=130", tag: data.tag || "mimbar-foreground-push",
      data: { url: data.url || "./" }
    })).catch(error => console.error("MIMBAR foreground notification:", error));
  });
  showStatus("Push configuration loaded. Enable this device to register it.");
}
async function register() {
  if (!state.configured) throw new Error("Remote push setup is waiting for the Firebase Web Push public key in push-config.json.");
  if (!("Notification" in window) || Notification.permission !== "granted") {
    throw new Error("Allow notifications on this phone first.");
  }
  if (state.busy) throw new Error("Please wait for the current notification setup to finish.");
  state.busy = true;
  try {
    showStatus("Registering this phone with MIMBAR…");
    if (!auth.currentUser) await signInAnonymously(auth);
    const registration = await navigator.serviceWorker.ready;
    const token = await getToken(messaging, {
      vapidKey: config.vapidPublicKey,
      serviceWorkerRegistration: registration
    });
    if (!token) throw new Error("Firebase did not return a push token for this device.");
    const platformText = (navigator.userAgent || "").toLowerCase();
    const platform = /iphone|ipad|ipod/.test(platformText) ? "iOS" : /android/.test(platformText) ? "Android" : /windows|macintosh|linux/.test(platformText) ? "Desktop" : "Other";
    const districtOffset = Number(document.getElementById("mdDistrict")?.value || 0);
    const appUrl = new URL("./", location.href).href;
    const call = httpsCallable(functions, "registerPushDevice");
    const result = await call({ token, platform, districtOffset, appUrl, timezone: "Asia/Brunei" });
    localStorage.setItem(DEVICE_KEY, result.data.deviceId);
    localStorage.setItem("mimbarPrayerNotificationsEnabled", "true");
    showStatus("This " + platform + " device is registered for remote notifications.");
    return result.data;
  } finally {
    state.busy = false;
  }
}
async function sendTest() {
  if (!state.configured) throw new Error("Remote push is not configured yet. The Firebase Web Push public key is still missing.");
  if (!localStorage.getItem(DEVICE_KEY)) await register();
  showStatus("Sending a remote test through Firebase…");
  const call = httpsCallable(functions, "sendPushTest");
  const result = await call({});
  showStatus("Remote test accepted by Firebase for " + result.data.sent + " device(s). Check the notification tray.");
  return result.data;
}
async function disable() {
  const deviceId = localStorage.getItem(DEVICE_KEY);
  if (deviceId && functions) {
    const call = httpsCallable(functions, "disablePushDevice");
    await call({ deviceId });
  }
  if (messaging) {
    try { await deleteToken(messaging); } catch (_) {}
  }
  localStorage.removeItem(DEVICE_KEY);
  localStorage.setItem("mimbarPrayerNotificationsEnabled", "false");
  showStatus("Remote notifications are disabled on this device.");
}
window.MIMBAR_REMOTE_PUSH = { get configured(){ return state.configured; }, get status(){ return state.status; }, register, test: sendTest, disable, refreshStatus: () => state.status };
setup().catch(error => {
  console.error("MIMBAR remote push setup:", error);
  showStatus("Remote push setup error: " + (error.message || "unknown error"));
});
