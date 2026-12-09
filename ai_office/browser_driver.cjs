"use strict";

const fs = require("node:fs");
const assert = require("node:assert/strict");
const { chromium } = require(process.env.AI_OFFICE_PLAYWRIGHT || "playwright");
const origin = "https://office.invalid";

async function inspect(browser, html, css, width) {
  const context = await browser.newContext({
    viewport: { width, height: 850 }, javaScriptEnabled: false, serviceWorkers: "block",
    acceptDownloads: false, reducedMotion: "reduce",
  });
  try {
    await context.route("**/*", route => {
      const url = route.request().url();
      if (url === origin + "/") {
        return route.fulfill({ contentType: "text/html; charset=utf-8", body: html, headers: {
          "Content-Security-Policy": "default-src 'none'; style-src 'self'; base-uri 'none'; form-action 'none'",
        } });
      }
      if (url === origin + "/style.css" && route.request().resourceType() === "stylesheet") {
        return route.fulfill({ contentType: "text/css; charset=utf-8", body: css });
      }
      return route.abort();
    });
    const page = await context.newPage();
    page.setDefaultTimeout(3500);
    await page.goto(origin, { waitUntil: "load" });
    assert.ok(await page.evaluate(() => [...document.styleSheets].some(s => s.href === location.origin + "/style.css")),
              "Browser did not load the stylesheet");
    const filter = page.locator("#projectFilter");
    const style = el => {
      const s = getComputedStyle(el);
      return { outline: s.outlineStyle, width: s.outlineWidth, offset: s.outlineOffset,
               color: s.outlineColor, border: s.borderColor, background: s.backgroundColor };
    };
    const blurred = await filter.evaluate(style);
    let reachable = false;
    for (let i = 0; i < 30 && !reachable; i++) {
      await page.keyboard.press("Tab");
      reachable = await filter.evaluate(el => document.activeElement === el && el.matches(":focus-visible"));
    }
    const focused = await filter.evaluate(style);
    const layout = await filter.evaluate(el => {
      const r = el.getBoundingClientRect();
      return { scrollWidth: document.documentElement.scrollWidth, viewport: innerWidth,
               filterVisible: el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })
                 && r.width > 0 && r.height > 0 && r.left >= 0 && r.right <= innerWidth };
    });
    return { blurred, focused, reachable, ...layout };
  } finally {
    await context.close();
  }
}

async function main() {
  const inputs = JSON.parse(fs.readFileSync(0, "utf8"));
  const focus = inputs.profile === "portal-project-focus";
  assert.ok(focus || inputs.profile === "portal-responsive");
  const channel = process.env.AI_OFFICE_BROWSER_CHANNEL || "chromium";
  assert.ok(["chromium", "msedge", "chrome"].includes(channel), "Unknown browser channel");
  const browser = await chromium.launch({ channel, headless: true, chromiumSandbox: true, timeout: 10000 });
  try {
    const widths = [1440, 390];
    const report = { profile: inputs.profile, channel, browserVersion: browser.version(), widths, failures: [], measurements: [] };
    for (const width of widths) {
      const baseline = await inspect(browser, inputs.html, inputs.baseline, width);
      const candidate = await inspect(browser, inputs.html, inputs.candidate, width);
      report.measurements.push({ width, baseline, candidate });
      const check = (ok, message) => { if (!ok) report.failures.push(width + "px: " + message); };
      check(candidate.viewport === width && candidate.scrollWidth <= width, "horizontal page overflow");
      check(candidate.filterVisible, "project selector hidden or outside viewport");
      check(candidate.reachable, "project selector unreachable with Tab");
      if (focus) {
        check(JSON.stringify(candidate.blurred) === JSON.stringify(baseline.blurred), "unfocused selector changed");
        const ring = candidate.focused;
        check(ring.outline === "solid" && ring.width === "3px" && ring.offset === "3px"
          && ring.color === "rgb(168, 240, 206)", "expected solid 3px mint focus outline with 3px offset");
      }
    }
    if (report.failures.length === 0) {
      report.summary = focus
        ? "At 1440px and 390px the project selector is reachable by Tab and shows a solid 3px mint outline with a 3px offset."
        : "At 1440px and 390px the project selector is visible, reachable by Tab, and the page has no horizontal overflow.";
    }
    process.stdout.write(JSON.stringify(report));
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error.message.split("\n").slice(0, 2).join(" "));
  process.exitCode = 1;
});
