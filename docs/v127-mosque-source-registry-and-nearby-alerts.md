# MIMBAR v127 — Mosque source registry and nearby-event alerts

## Registry seed
- `data/mosque-source-registry.json` contains 65 mosque, surau and balai ibadat names transcribed from the MORA-linked BIBD Quickpay directory.
- The directory page is a starter source, not a complete or independently verified national master register. Reconcile against the latest full JHEM list before claiming full coverage.
- Social account URLs are deliberately null until independently matched to the institution. Never infer handles from mosque names.

## Social account discovery workflow
1. Use the official MORA/JHEM directory to establish each institution's canonical name and district.
2. Search public web-indexed pages for candidate Facebook, Instagram and YouTube accounts using the exact institution name and common spelling variants.
3. Record candidate URLs separately from confirmed URLs. Confirm through a link from an official institution/government page, a verified cross-link, or direct confirmation from the mosque/JHEM.
4. Public page visibility does not automatically grant permission to automate collection. Use Meta's approved API/product access and the relevant permissions; do not scrape login-gated or restricted content.
5. For each collected post retain platform, account URL, post URL, posted-at timestamp, checked-at timestamp, and evidence used to match the account.
6. Extract an event only where the post itself supports it. Keep unknown date/time/venue fields null. Never use post publication date as event date.
7. Deduplicate by canonical post URL, then by normalized title + event date + venue. Preserve source provenance when duplicates are found.

## Event state rules
- Upcoming: confirmed event date/time is in the future.
- Happening now: both a confirmed start and end time exist and current Brunei time is within that interval.
- Past: confirmed end time has passed; if only a date is known, move to Past only after the local event date has ended.
- Incomplete: no reliable event date, or insufficient time details for a real-time status. Keep out of Happening now.
- Display source name, original post/page URL, publication date when available, last checked time, and confidence state.

## Nearby masjid / live event notification — next milestone
- Ask the user for location permission in context and explain why it is needed.
- Start with foreground location while MIMBAR is open. Match coordinates against a verified mosque coordinates dataset and calculate distance locally.
- Show a compact in-app banner only when a nearby mosque has an event whose confirmed start/end window includes the current Brunei time.
- Include mosque name, event title, distance, end time if known, and original source link.
- Avoid repeated alerts using a local dismissal/cooldown policy; allow the user to disable nearby alerts.
- Do not claim background geofencing or guaranteed notifications while the app is closed. iOS web apps have platform and installation requirements for web push, and browser geolocation is permission-based. Implement background push only after a supported push service, user opt-in, and real-device tests are in place.
- Never upload precise user coordinates to the event collector. Perform proximity matching on-device unless the user explicitly opts into a separate service.

## Release checks
- Verify registry source/date and district classification.
- Confirm candidate social accounts before changing their status to confirmed.
- Validate all event timestamps in Asia/Brunei.
- Test location denial, permission revocation, no nearby mosque, nearby mosque without an active event, and one active event.
- Test iPhone Safari, iOS Home Screen web app, Android Chrome and desktop.
