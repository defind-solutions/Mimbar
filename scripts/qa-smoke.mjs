import { readFileSync, existsSync, mkdtempSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";

const root = process.cwd();
const read = (name) => readFileSync(join(root, name), "utf8");
const failures = [];
const warnings = [];
const pass = (message) => console.log(`PASS  ${message}`);
const fail = (message) => failures.push(message);
const warn = (message) => warnings.push(message);
const html = read("index.html");
const manifest = JSON.parse(read("manifest.json"));
const sw = read("sw.js");

for (const marker of [
  'id="home"', 'id="live"', 'id="local"', 'id="verify"',
  'id="library"', 'id="explore"', 'id="saved"', 'id="help"',
  'id="homeNextPrayer"', 'id="homePrayerCountdown"',
  'id="homeNearestLaunch"', 'id="homeNearestModal"',
  'id="mimbarKristalAudio"', 'id="mimbarKristalPlay"',
  'id="homeEventsList"', 'id="pip"', 'id="helpPip"',
  'MIMBAR_DAILY', 'MIMBAR_COMPATIBILITY', 'renderLiveCandidates', 'searchLiveHadith', 'MIMBAR_FIREBASE',
]) {
  if (html.includes(marker)) pass(`Required app surface found: ${marker}`);
  else fail(`Missing required app surface: ${marker}`);
}

if (/name=["']viewport["'][^>]*viewport-fit=cover/i.test(html)) pass("Viewport supports device safe areas");
else fail("Viewport is missing viewport-fit=cover");

if (/@media\s*\(max-width:\s*700px\)/.test(html) && /@media\s*\(min-width:\s*701px\)/.test(html)) pass("Mobile and larger-screen responsive rules detected");
else warn("Responsive breakpoints need manual review");

if (manifest.display === "standalone" && manifest.start_url && manifest.scope) pass("PWA manifest has standalone display, start URL and scope");
else fail("PWA manifest is incomplete");

for (const icon of manifest.icons ?? []) {
  const path = icon.src.replace(/^\.\//, "");
  if (existsSync(join(root, path))) pass(`PWA icon asset exists: ${path}`);
  else fail(`PWA icon asset missing: ${path}`);
}

if (/navigator\.serviceWorker\.register\(['"]\.\/sw\.js\?v=/.test(html)) pass("Service worker registration found");
else fail("Service worker registration missing");

const cacheName = sw.match(/const\s+CACHE\s*=\s*['"]([^'"]+)['"]/);
if (cacheName && cacheName[1].startsWith("mimbar-pwa-")) pass(`Versioned service-worker cache found: ${cacheName[1]}`);
else fail("Service-worker cache name is missing or not versioned");

const inlineScripts = [...html.matchAll(/<script\b(?![^>]*\bsrc\s*=)[^>]*>([\s\S]*?)<\/script>/gi)]
  .map((match) => match[1]).filter((code) => code.trim());
if (!inlineScripts.length) fail("No inline application script found");
else {
  const dir = mkdtempSync(join(tmpdir(), "mimbar-qa-"));
  try {
    inlineScripts.forEach((code, index) => {
      const file = join(dir, `inline-${index}.js`);
      writeFileSync(file, code);
      const result = spawnSync(process.execPath, ["--check", file], { encoding: "utf8" });
      if (result.status === 0) pass(`Inline JavaScript syntax check ${index + 1}`);
      else fail(`Inline JavaScript syntax error ${index + 1}: ${result.stderr || result.stdout}`);
    });
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

const speechApi = html.includes("window.SpeechRecognition") || html.includes("window.webkitSpeechRecognition");
const recorderApi = html.includes("window.MediaRecorder") && html.includes("getUserMedia");
if (speechApi || recorderApi) pass("Live capture speech-recognition and/or recording fallback code detected");
else warn("Live capture browser APIs were not detected; test microphone compatibility carefully.");
if (/Illustrative preview/i.test(html)) warn("Some reference or data panels may contain illustrative preview copy; verify live source integration before production sign-off.");
for (const marker of ["mimbar-v103-cinematic-home", "home-image-credits", "Sultan_Omar_Ali_Saifuddin_Mosque", "QiblaMat.jpg"]) {
  if (html.includes(marker)) pass(`Cinematic home element found: ${marker}`);
  else fail(`Missing cinematic home element: ${marker}`);
}

for (const message of warnings) console.log(`WARN  ${message}`);
for (const message of failures) console.error(`FAIL  ${message}`);
console.log(`\nMIMBAR QA smoke: ${failures.length} failure(s), ${warnings.length} warning(s).`);
if (failures.length) process.exit(1);
