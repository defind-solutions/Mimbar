import { createServer } from "node:http";
import { readFileSync, existsSync, mkdirSync, writeFileSync } from "node:fs";
import { extname, resolve, sep } from "node:path";
import assert from "node:assert/strict";
import { chromium } from "playwright";

const root = process.cwd();
const out = resolve(root, "artifacts");
mkdirSync(out, { recursive: true });
const mime = { ".html":"text/html; charset=utf-8", ".js":"text/javascript", ".css":"text/css", ".json":"application/json", ".svg":"image/svg+xml", ".png":"image/png", ".jpg":"image/jpeg", ".jpeg":"image/jpeg" };
const server = createServer((req, res) => {
  const pathname = decodeURIComponent(new URL(req.url, "http://127.0.0.1").pathname);
  const rel = pathname === "/" ? "index.html" : pathname.replace(/^\/+/, "");
  const file = resolve(root, rel);
  if (file !== root && !file.startsWith(root + sep)) { res.writeHead(403).end("Forbidden"); return; }
  if (!existsSync(file)) { res.writeHead(404).end("Not found"); return; }
  try { res.writeHead(200, { "content-type": mime[extname(file)] || "application/octet-stream", "cache-control":"no-store" }); res.end(readFileSync(file)); }
  catch { res.writeHead(500).end("Read error"); }
});
await new Promise((resolveListen) => server.listen(4173, "127.0.0.1", resolveListen));

const cases = [
  { name:"iphone-viewport", viewport:{width:390,height:844}, isMobile:true, hasTouch:true, deviceScaleFactor:3 },
  { name:"android-viewport", viewport:{width:412,height:915}, isMobile:true, hasTouch:true, deviceScaleFactor:2.75 },
  { name:"tablet-viewport", viewport:{width:820,height:1180}, isMobile:false, hasTouch:true, deviceScaleFactor:2 },
  { name:"desktop-web", viewport:{width:1440,height:900}, isMobile:false, hasTouch:false, deviceScaleFactor:1 }
];

let browser;
try {
  browser = await chromium.launch({ headless:true });
  for (const item of cases) {
    const context = await browser.newContext({ viewport:item.viewport, isMobile:item.isMobile, hasTouch:item.hasTouch, deviceScaleFactor:item.deviceScaleFactor });
    const page = await context.newPage();
    const pageErrors = [];
    page.on("pageerror", error => pageErrors.push(error.message));
    await page.goto("http://127.0.0.1:4173/", { waitUntil:"domcontentloaded" });
    await page.waitForTimeout(500);

    const initial = await page.evaluate(() => ({
      viewport: innerWidth,
      document: document.documentElement.scrollWidth,
      homeVisible: !!document.querySelector("#home.page.active"),
      hero: !!document.querySelector("#home .home-compact-hero"),
      prayer: !!document.querySelector("#homePrayerCountdown"),
      nearest: !!document.querySelector("#homeNearestLaunch"),
      radio: !!document.querySelector("#mimbarKristalAudio"),
      explore: !!document.querySelector("#homeExploreLaunch"),
      build: document.querySelector('meta[name="mimbar-build"]')?.content || ""
    }));
    assert.ok(initial.homeVisible, `${item.name}: home page is not active`);
    assert.ok(initial.hero && initial.prayer && initial.nearest && initial.radio && initial.explore, `${item.name}: a key home feature is missing`);
    assert.ok(initial.document <= initial.viewport + 1, `${item.name}: horizontal overflow (${initial.document}px > ${initial.viewport}px)`);
    assert.equal(initial.build, "v103-cinematic-home", `${item.name}: wrong build identifier`);

    const exploreButton = page.locator("#homeExploreLaunch");
    await exploreButton.click();
    await page.locator("#homeExploreModal").waitFor({ state:"visible", timeout:3000 });
    const featureCount = await page.locator("#homeExploreModal .home-explore-list button").count();
    assert.equal(featureCount, 7, `${item.name}: expected all seven feature shortcuts in Explore PIP`);
    await page.locator("#homeExploreModal [data-explore-close]").first().click();
    await page.locator("#homeExploreModal").waitFor({ state:"hidden", timeout:3000 });

    await page.locator("#homeNearestLaunch").click();
    await page.locator("#homeNearestModal").waitFor({ state:"visible", timeout:3000 });
    await page.locator("#homeNearestModal [data-nearest-close]").last().click();
    await page.locator("#homeNearestModal").waitFor({ state:"hidden", timeout:3000 });

    const visual = await page.evaluate(() => ({
      heroBg: getComputedStyle(document.querySelector("#home .home-compact-hero")).backgroundColor,
      mosqueBg: getComputedStyle(document.querySelector("#homeNearestLaunch")).backgroundImage,
      radioBg: getComputedStyle(document.querySelector("#home .home-quran-radio")).backgroundImage,
      featureGrid: getComputedStyle(document.querySelector("#home .home-photo-discover-grid")).display
    }));
    assert.ok(visual.mosqueBg.includes("wikipedia.org"), `${item.name}: mosque image background missing`);
    assert.ok(visual.radioBg.includes("mimbar-hero-learning.png"), `${item.name}: Quran radio background missing`);
    assert.equal(visual.featureGrid, "none", `${item.name}: secondary feature grid should remain inside Explore PIP`);

    await page.screenshot({ path:resolve(out, `${item.name}.png`), fullPage:true });
    assert.equal(pageErrors.length, 0, `${item.name}: uncaught page errors: ${pageErrors.join(" | ")}`);
    console.log(`PASS  ${item.name}: responsive layout, home essentials, Explore PIP, nearest masjid dialog and media panel`);
    await context.close();
  }
} finally {
  if (browser) await browser.close();
  await new Promise(resolveClose => server.close(resolveClose));
}
