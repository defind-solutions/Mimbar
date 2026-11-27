MIMBAR PWA preview — updated brand package

Upload every item in this folder to the ROOT of the GitHub repository, replacing files with the same names.
Ensure index.html, manifest.json, sw.js and all icon PNGs are visible at repository root.

Updated branding:
- Approved pastel mihrab, crescent, Quran and mimbar emblem.
- Sidebar brand mark now uses the approved emblem (no Arabic-letter placeholder).
- Tagline: SHARE · LEARN · EXPLORE.
- Android icons: 192px, 512px and maskable 512px.
- iOS home-screen icon: apple-touch-icon.png (180px).
- Browser favicon: favicon-32.png.
- Manifest and service-worker cache updated.

Responsive behaviour:
- One HTML app adapts to desktop, tablet, mobile portrait and mobile landscape.
- orientation is set to any; the app adapts rather than forcing device rotation.

Deploy:
1. Extract this ZIP.
2. Upload the CONTENTS directly into the root of the Mimbar GitHub repository.
3. Replace existing files and commit changes.
4. GitHub Pages should redeploy from main / (root).
5. Refresh the website. If the old PWA icon remains, remove the old home-screen shortcut and install again.

Limitations:
Live English translation, verified Quran/Hadith matching, authoritative mosque directory, cloud sync and Firebase are not connected in this frontend preview.
