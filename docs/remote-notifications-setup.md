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
3. In Firestore → Rules, publish the contents of `firestore.rules` from this repository. These rules let an anonymous signed-in device write only its own device record and create/read its own test request. Device-token documents cannot be read by web clients.
4. In Google Cloud IAM, confirm the service account stored in GitHub Actions secret `FIREBASE_SERVICE_ACCOUNT_MIMBAR_6C060` has permission `cloudmessaging.messages.create` (Firebase Cloud Messaging API Admin role). Do not share or commit its JSON key.
5. Keep the Web Push public VAPID key in `push-config.json`; it is public. Never put the VAPID private key in the repository.

## GitHub Actions
- Workflow: **MIMBAR Firebase prayer notifications (free scheduler)**.
- It runs every five minutes and can also be run manually with **Run workflow**.
- Standard GitHub-hosted runner usage is free for public repositories.
- The app's remote-test button queues a request in Firestore; the next workflow run processes it. A scheduled test can therefore take up to about five minutes, and manual workflow dispatch can be used for immediate troubleshooting.

## Prayer notifications
- All five prayers are available independently: Subuh, Zohor, Asar, Maghrib and Isyak.
- Each device stores its own enabled-prayer list and district offset.
- The runner deduplicates each prayer/device/day and never sends Syuruk as a prayer alert.
- The currently committed official MORA data file covers December 2026 only. Add the next official MORA timetable before expecting alerts in January 2027. No prayer times are invented when a date is missing.

## Important
- Keep the Firebase project on Spark. Do not run the old **Deploy MIMBAR Firebase push backend** workflow; it deploys Cloud Functions and requires billing-enabled Google Cloud services.
- The old Cloud Functions source is retained for reference but the new client path does not call it.
