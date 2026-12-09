# MIMBAR v103 — cross-platform test plan

## Release intent

This is a separate test release branch. It must not replace the production deployment until the app passes the checks below. The v102 cinematic HTML preview is a design reference only; it must not be copied over the functional app because it does not contain the full application feature set.

## 1. Automated checks

GitHub Actions runs the static app/PWA smoke test on pushes to this branch, pull requests to `main`, and manual dispatch. It checks:
- Required app pages and key home-screen controls remain present.
- iOS safe-area viewport support and responsive breakpoints exist.
- PWA manifest and referenced icon assets exist.
- Service worker registration and versioned cache are present.
- Inline application JavaScript parses successfully.

The workflow uploads a `mimbar-v103-test-build` artifact for 14 days. These checks do not emulate real devices and do not prove microphone, location, audio, prayer calculations, Firebase or source verification work at runtime.

## 2. iPhone / iOS

Test current supported iOS Safari and Add to Home Screen installation:
- [ ] Initial load, refresh, offline/reconnect and update to the latest service-worker cache.
- [ ] Portrait and landscape layouts; no horizontal scrolling or clipped cards.
- [ ] Safe areas, Dynamic Island/notch, home indicator and browser chrome.
- [ ] Bottom navigation does not cover content; every modal/PIP close control is visible.
- [ ] Scrolling remains smooth on long pages and within dialogs/PIP.
- [ ] Text remains readable; no unwanted pinch zoom; controls have comfortable touch targets.
- [ ] Microphone and location permission prompts behave clearly.
- [ ] Quran FM starts/stops and volume controls work without redirecting away from MIMBAR.
- [ ] Prayer timetable date, district, current/next prayer and countdown are correct against the official MORA timetable.
- [ ] Nearby masjid permission, distance and result are plausible for the device's actual location.
- [ ] Qibla compass handles permission denial and device-orientation support gracefully.

Record device model, iOS version, browser, build ID and screenshots/video for every defect.

## 3. Android

Test Chrome browser and Add to Home Screen / installed PWA:
- [ ] Installation, launch, refresh and service-worker update.
- [ ] Responsive layout across narrow and large phone widths; portrait and landscape.
- [ ] Android system bars, status/navigation areas, scrolling and keyboard overlays.
- [ ] Microphone/location permission grant, denial and later re-enable.
- [ ] Quran FM playback and volume.
- [ ] Prayer timetable, countdown, district selection, nearby masjid and Qibla.
- [ ] Navigation, PIP, dialogs, library and saved notes.

Record device model, Android version, Chrome version, build ID and evidence.

## 4. Web / desktop / tablet

Test current Chrome, Safari and Firefox where available:
- [ ] Desktop, tablet and mobile-width responsive layouts.
- [ ] Navigation, language switching, cards, PIP/dialogs and keyboard focus.
- [ ] No uncaught console errors or failed required network requests.
- [ ] Firebase-backed features, data persistence and authentication (if enabled).
- [ ] Quran/Hadith reference checks show the actual source and verification state.
- [ ] Audio playback and location features degrade gracefully when unsupported.

## 5. Feature regression gate

- [ ] Live khutbah capture and transcription/translation tested with live speech.
- [ ] Audio/video file and YouTube URL ingestion tested if those controls are present.
- [ ] Quran text lookup and verse matching tested against configured source corpus.
- [ ] Hadith matching, grading labels and unverified/paraphrased warnings tested.
- [ ] Prayer calculations verified against MORA for the selected district and date.
- [ ] Nearby masjid search sorted by actual distance; no distant default mosque substituted.
- [ ] Qibla bearing verified for known locations.
- [ ] Quran FM radio stream works in-page.
- [ ] MORA announcements, library, saved notes, language switching and help tested.

Important known limitation to verify: the existing microphone test path currently says transcription is not connected. Do not report live translation as passed unless a real transcript is captured from the khutbah/audio input and the translated output is verified.

## 6. Release acceptance

A platform is marked **PASS** only after real-device/browser testing and evidence are recorded. Static CI passing is not a substitute for this.

- [ ] iOS PASS
- [ ] Android PASS
- [ ] Web PASS
- [ ] Existing-feature regression PASS
- [ ] No critical/high-severity defects open
- [ ] Production rollback path confirmed

Production deployment remains blocked until all release gates pass.
