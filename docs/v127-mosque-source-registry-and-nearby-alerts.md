# MIMBAR v127 — Brunei mosque source registry and nearby-event alerts

## Official sources and authority
1. **Primary canonical directory:** JHEM “Senarai Masjid, Surau dan Balai Ibadat” — https://www.mora.gov.bn/SitePages/SenaraiMasjid/Forms/ViewAll.aspx. The official JHEM page links to this directory. Automated extraction was not available during this update; treat it as the authority for future corrections and refreshes.
2. **2026 supplemental list:** MORA “Senarai Masjid-Masjid yang Mempunyai Kemudahan Penyempurnaan Jenazah”, updated 21 May 2026 — https://www.mora.gov.bn/SiteCollectionDocuments/Senarai%20masjid%20yang%20ada%20pengurusan%20jenazah.pdf. The PDF has district tables naming facilities and showing funeral-related amenities. The registry transcribes the 119 names and facility categories; do not mistake its funeral-facility columns for general amenities or live operating status.
3. **Supporting cross-check:** MORA BIBD Quickpay listing — https://www.mora.gov.bn/SitePages/Perkhidmatan%20BIBD%20Quickpay.aspx. This is a payment-list source and may have a narrower scope.
4. **Legacy supporting contacts:** MORA Pengurusan Jenazah page — https://www.mora.gov.bn/SitePages/Pengurusan%20Jenazah.aspx. Its page footer says updated 6 November 2023; use as older contact evidence only.
5. **Statistical benchmark:** DEPS Brunei Darussalam Statistical Yearbook 2024, Table 13.2 — https://jpes.mofe.gov.bn/wp-content/uploads/2025/09/YearBook.pdf#page=114. Totals: 103 mosques, 5 surau and 11 balai ibadat (119 total), with district breakdown matching the 2026 PDF's 119 rows.

## Registry coverage
- `data/mosque-source-registry.json` contains 119 named facility entries transcribed from the 2026 MORA/JHEM PDF: Brunei-Muara 67, Tutong 28, Belait 13, Temburong 11.
- Facility types from the PDF's row groups: 103 masjid, 5 surau and 11 balai ibadat.
- The district/category counts match the DEPS 2024 statistical benchmark. This is a consistency check, not proof that the supplemental PDF is the live master register.
- The full JHEM directory link is recorded as primary source, but its page was not machine-readable in this retrieval. Recheck it manually or through an authorised structured feed before claiming the data is fully reconciled.
- Where a 2026 PDF row indicates a surau is temporarily closed (Belabau and Mapol, Tutong), preserve that as a source-specific operational note in a later data enrichment; do not silently classify it as open.
- No latitude/longitude values have been invented. All locations remain `coordinates-needed` until verified.
- No social handles have been guessed or marked confirmed.

## Social account discovery workflow
1. Use the official JHEM directory to establish each institution's canonical name and district.
2. Search public web-indexed pages for candidate Facebook, Instagram and YouTube accounts using exact names and spelling variants.
3. Confirm through an official institution/government link, verified cross-link, or direct confirmation from mosque/JHEM.
4. Public page visibility does not automatically grant permission to automate collection. Use approved API/product access and relevant permissions; do not scrape login-gated or restricted content.
5. Retain platform, account URL, post URL, posted-at, checked-at, and evidence used to match the account.
6. Extract event details only where the post itself supports them. Unknown date/time/venue stays null; never use post publication date as event date.
7. Deduplicate by canonical post URL, then normalized title + event date + venue.

## Event state rules
- Upcoming: confirmed event date/time is in the future.
- Happening now: confirmed start and end times exist and current Brunei time is within that interval.
- Past: confirmed end time has passed; if only a date is known, move to Past only after the local event date has ended.
- Incomplete: no reliable event date or insufficient time details. Keep out of Happening now.
- Display source name, original post/page URL, publication date when available, last checked time and confidence state.

## Nearby masjid / live event notification
- Ask for location permission in context and explain why.
- Start with foreground location while MIMBAR is open. Match coordinates against verified mosque coordinates and calculate distance locally.
- Show a compact in-app banner only when a nearby mosque has an event whose confirmed start/end window includes current Brunei time.
- Never upload precise user coordinates to the event collector.
- Do not claim background geofencing or guaranteed notifications while app is closed until push service, opt-in and real-device tests are complete.

## Release checks
- Reconcile all 119 names against the live JHEM master directory and resolve naming/status changes.
- Enrich official phone numbers only from authoritative sources and mark their source/update date.
- Confirm candidate social accounts before marking them confirmed.
- Add verified coordinates before enabling proximity alerts.
- Validate event timestamps in Asia/Brunei.
- Test iPhone Safari, iOS Home Screen web app, Android Chrome and desktop.
