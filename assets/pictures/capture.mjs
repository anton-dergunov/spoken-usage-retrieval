#!/usr/bin/env node
// Takes the captures of the web demo that the pictures in this directory use.
//
//   uv run speech-retrieval serve --port 8000 --web-dist web/dist     # with a corpus of your own
//   node assets/pictures/capture.mjs                                  # every shot
//   node assets/pictures/capture.mjs demo --url http://localhost:8123 # one, from another address
//
// Needs `npm ci --prefix web` and an installed Google Chrome: the browser that Playwright brings
// cannot decode the video. See README.md for what each shot shows.

import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../..");
const { chromium } = createRequire(join(root, "web/package.json"))("playwright-core");

// The demo stacks its three selectors above the search box. A picture needs the height, so here
// they stand in one row, and the page starts at the search.
const COMPACT = `
  .topbar, .search-intro h1 { display: none !important; }
  .search-intro { padding: 18px 0 20px !important; max-width: none !important; display: flex; flex-wrap: wrap; gap: 0 22px; }
  .search-box { order: -1; flex: 0 0 100%; margin-bottom: 14px !important; }
  .language-picker { width: auto !important; margin: 0 !important; }
  main { padding: 0 26px 30px !important; }
`;

const SHOTS = {
  // The query, its ranked results, and the clip of the result whose text starts as given, playing.
  demo: { query: "dar un paseo", language: "es", target: "en", select: "Hoy me voy a dar un paseo", playUntil: 2.6 },
};

const args = process.argv.slice(2);
const at = args.indexOf("--url");
const url = at < 0 ? "http://localhost:8000" : args.splice(at, 2)[1];
const names = args.length ? args : Object.keys(SHOTS);

mkdirSync(join(here, "shots"), { recursive: true });
const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  // The scale is Chrome's own: set through the page instead, the embedded video is drawn at half size.
  args: ["--autoplay-policy=no-user-gesture-required", "--force-device-scale-factor=2", "--window-size=1180,980"],
});
try {
  for (const name of names) {
    const shot = SHOTS[name];
    const page = await browser.newPage({ viewport: null, colorScheme: "light", locale: "en-GB" });
    const query = new URLSearchParams({ q: shot.query, language: shot.language, target: shot.target });
    await page.goto(`${url}/?${query}`, { waitUntil: "domcontentloaded" });
    await page.addStyleTag({ content: COMPACT });
    await page.locator(".result-card", { hasText: shot.select }).first().click();
    await page.locator(".sur-player__target-text").waitFor({ timeout: 60_000 });
    const reaches = (seconds) => page.waitForFunction(
      (until) => Number(document.querySelector(".sur-player__range")?.value ?? 0) >= until,
      seconds, { timeout: 12_000, polling: 30 },
    );
    try {
      // Played once to the end, so that the video is loaded and sharp, then again up to the moment.
      await page.locator(".sur-player__stage-play, .sur-player__transport-primary").first().click();
      await reaches(shot.playUntil + 2);
      await page.locator(".sur-player__transport-secondary").click();
      await page.waitForTimeout(600);
      const primary = page.locator(".sur-player__transport-primary");
      if (/play/i.test(await primary.getAttribute("aria-label") ?? "")) await primary.click();
      await reaches(shot.playUntil);
    } catch {
      console.error(`${name}: the clip did not play; look at the capture before using it`);
    }
    await page.evaluate(() => window.scrollTo(0, 0));
    const target = join(here, "shots", `${name}.png`);
    await page.screenshot({ path: target });
    try { execFileSync("pngquant", ["--force", "--skip-if-larger", "--output", target, "256", target]); } catch { /* kept as written */ }
    console.log(`shots/${name}.png`);
    await page.close();
  }
} finally {
  await browser.close();
}
