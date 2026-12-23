# MIMBAR native dashboard widgets

This branch prepares the native widget integration without changing the live GitHub Pages PWA.

## Product shape
One all-in-one dashboard, with responsive layouts:
- Android: Glance/AppWidget, compact and expanded sizes.
- iOS: WidgetKit, small/medium/large families where the OS permits.
- Bahasa Melayu first; English available as a secondary locale.
- Shared data contract and deep links into the existing MIMBAR PWA.

## Dashboard content
1. Hijri and Gregorian date (Brunei timezone, Asia/Brunei).
2. Official Brunei/MORA prayer times and next-prayer countdown.
3. Quran radio play/open shortcut.
4. Qibla shortcut.
5. Nearby masjid shortcut.
6. Live khutbah, Quran/Hadith checker, events and library shortcuts.

## Reliability rules
- Prayer times must only come from the existing MIMBAR official MORA daily prayer records in Firestore `publicContent` (contentType=`prayer-times`, date=`YYYY-MM-DD`, prayers object). Never substitute a guessed timetable or a generic third-party calculation.
- If today's official record is missing or stale, show “Jadual rasmi tidak tersedia” and link to MIMBAR; do not display invented times.
- The widget is read-only. Live microphone capture, audio playback controls, Qibla sensor calibration and full search remain in the app.
- iOS WidgetKit and Android widget refresh are OS scheduled, not guaranteed every second. Countdown text is recalculated whenever the widget is refreshed; a per-second live countdown cannot be promised by the OS.
- Keep all platform data in one versioned JSON contract. Never embed Firebase admin credentials or service-account keys in the app/widget.
- Deep links must fall back to the public PWA URL if the app is not installed.

## Integration plan
1. Add native Android and iOS companion shells with a shared data adapter.
2. Connect the adapter to the same public MIMBAR prayer/event data; validate Firestore rules and offline/cache behaviour.
3. Add Android Glance widget and iOS WidgetKit extension using the shared contract.
4. Test timezone/date boundaries, missing records, stale cache, no network, small screens, font scaling, VoiceOver/TalkBack and deep-link fallbacks.
5. Add CI build checks. Distribute Android test builds and iOS TestFlight builds only after signing and device testing.

## Current status
This branch contains the widget contract and platform rendering starters. It is not yet a signed/installable Android or iOS app. Native project shells, Firebase adapter, app-group/Glance storage wiring, signing and physical-device validation are still required before calling it production-ready.

## Design
Use MIMBAR's existing palette: deep forest green, warm ivory, muted sage and restrained sand-gold. Avoid generic square dashboard tiles; use a single continuous rounded surface with clear typographic hierarchy and outlined feature glyphs.
