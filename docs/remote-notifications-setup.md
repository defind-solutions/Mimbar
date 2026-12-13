# MIMBAR remote notifications — deployment and test

## What is implemented in this repository
- Firebase Cloud Messaging device-token registration for the signed-in anonymous MIMBAR user.
- A callable remote-test function that sends a data-only push to that user's registered devices.
- A scheduled prayer-reminder function running every minute in `Asia/Brunei`.
- A Firebase Messaging service-worker handler for background notifications and a foreground handler in the app.
- Device disable/unregister support.
- Official MORA December 2026 prayer times transcribed from the existing MIMBAR timetable, with the district offsets already documented in the app: Brunei-Muara/Temburong +0, Tutong +1 minute, Belait +3 minutes.

## Required setup before remote testing
1. In Firebase Console for project `mimbar-6c060`, open Project settings → Cloud Messaging → Web configuration / Web Push certificates. Generate or copy the Web Push certificate **public VAPID key**.
2. Put that public key in `push-config.json` as `vapidPublicKey`. This key is public and may be committed. Never put a VAPID private key or service-account JSON in the repository.
3. Enable Anonymous sign-in in Firebase Authentication (the app already uses anonymous Firebase Auth).
4. Upgrade the Firebase project to the Blaze billing plan and enable the Cloud Functions, Cloud Scheduler, Cloud Build, Artifact Registry, Eventarc and Cloud Run services required by Firebase Functions v2 and scheduled functions. Scheduled Cloud Functions require a billing-enabled project; charges depend on actual usage.
5. Add a deployment service-account JSON as the GitHub repository Actions secret named `FIREBASE_SERVICE_ACCOUNT_MIMBAR_6C060`. The service account needs permission to deploy Cloud Functions and related build/run/scheduler resources and to act as the Functions runtime service account. Do not paste this JSON into chat or commit it.
6. Run the GitHub Actions workflow **Deploy MIMBAR Firebase push backend** manually. Confirm all three functions deploy: `registerPushDevice`, `sendPushTest`, and `sendPrayerReminders`.

## Device test
1. Open the deployed MIMBAR site on the phone and refresh it after the Pages deployment.
2. Install/update the Home Screen app if the service worker update prompt does not refresh it automatically.
3. Open the bell → Prayer notifications → **Enable & register this phone**. Allow the operating system permission.
4. Confirm the panel says the phone is registered.
5. Tap **Send remote test notification**. This must be sent by Firebase Cloud Messaging, not by the local `showNotification` test.
6. Repeat on the other phone. Each phone registers its own token.
7. Test again with MIMBAR closed. Verify that tapping the notification opens MIMBAR.

## Prayer schedule scope and safety
- The scheduled function currently has an official MORA data row for December 2026 only, copied from the same MORA Taqwim table already embedded in the app.
- It sends Subuh, Zohor, Asar, Maghrib and Isyak reminders at the official time adjusted by the selected district offset. Syuruk is not a prayer reminder.
- No estimate is substituted when an official row is missing. The function logs and skips dates outside the loaded official timetable.
- Add the next official MORA timetable before expecting scheduled prayer alerts beyond December 2026.
- The scheduler runs once per minute. Delivery can be delayed by scheduler and FCM processing; it is not a guaranteed second-accurate alarm.
