# MIMBAR remote notifications — free Firebase + GitHub Actions setup

## Architecture
- Firebase Cloud Messaging remains the push delivery service.
- Firebase Anonymous Authentication identifies each installation.
- Cloud Firestore stores private device tokens and prayer preferences.
- GitHub Actions runs the scheduler every five minutes and sends FCM HTTP v1 messages using the repository Actions secret.
- This avoids deploying scheduled Firebase Cloud Functions and does not require Cloudflare or a Firebase billing upgrade.

## One-time Firebase setup
1. Confirm Firebase Authentication → Sign-in method → Anonymous is enabled.
2. Confirm a default Cloud Firestore database exists for project `mimbar-6c060`. Firestore has a no-cost Spark quota; keep the project on Spark and do not link a billing account.
3. In Firebase Console → Firestore Database → Rules, merge/publish the rules in `firestore.rules`. The rules preserve the app's public Quran/Hadith data reads and private live-transcript records, while allowing each signed-in anonymous installation to write only its own push device record and test request. Device-token documents cannot be read by web clients.
4. The automated rules-deploy attempt was blocked because the GitHub service account lacks `serviceusage.services.get` for the Firestore API. This is an IAM permission issue, not a billing requirement. If you prefer CLI deployment, grant the deployment service account Service Usage Viewer and Firebase Rules Admin, then run `firebase deploy --only firestore:rules --project mimbar-6c060`. Otherwise publish the rules in the Firebase Console as described above.
5. In Google Cloud IAM, confirm the service account stored in GitHub Actions secret `FIREBASE_SERVICE_ACCOUNT_MIMBAR_6C060` has permission `cloudmessaging.messages.create` (Firebase Cloud Messaging API Admin role). Do not share or commit its JSON key.
6. Keep the Web Push public VAPID key in `push-config.json`; it is public. Never put the VAPID private key in the repository.

## GitHub Actions
- Workflow: **MIMBAR Firebase prayer notifications (free scheduler)**.
- It runs every five minutes and can also be run manually with **Run workflow**.
- Standard GitHub-hosted runner usage is free for public repositories.
- The app's remote-test button queues a request in Firestore; the next workflow run processes it. A scheduled test can therefore take up to about five minutes.

## Prayer notifications
- All five prayers are available independently: Subuh, Zohor, Asar, Maghrib and Isyak.
- Each device stores its own enabled-prayer list and district offset.
- The runner deduplicates each prayer/device/day and never sends Syuruk as a prayer alert.
- The currently committed official MORA data file covers December 2026 only. Add the next official MORA timetable before expecting alerts in January 2027. No prayer times are invented when a date is missing.

## Important
- Keep the Firebase project on Spark. Do not run the old **Deploy MIMBAR Firebase push backend** workflow; it deploys Cloud Functions and requires billing-enabled Google Cloud services.
- The old Cloud Functions source is retained for reference but the new client path does not call it.
