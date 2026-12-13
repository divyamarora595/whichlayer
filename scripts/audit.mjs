// axe scan, keyboard and reduced motion checks, and Lighthouse for docs/index.html.
// Usage: node audit.mjs <output folder>   (run from the repository root)
import { execFile } from "node:child_process";
import { createServer } from "node:http";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { promisify } from "node:util";
import { AxeBuilder } from "@axe-core/playwright";
import { chromium } from "playwright";

const out = process.argv[2];
mkdirSync(out, { recursive: true });
const html = readFileSync("docs/index.html");
const server = createServer((request, response) => {
  response.writeHead(200, { "content-type": "text/html; charset=utf-8" });
  response.end(html);
}).listen(8765);
const url = "http://127.0.0.1:8765/index.html";
const check = (ok, what) => { if (!ok) throw new Error(`check failed: ${what}`); console.log(`ok: ${what}`); };

const browser = await chromium.launch();
const context = await browser.newContext({ reducedMotion: "reduce" });
const page = await context.newPage();
await page.goto(url);

const axe = await new AxeBuilder({ page }).analyze();
const violations = axe.violations.map((v) => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.map((n) => n.target.join(" ")) }));
writeFileSync(join(out, "axe.json"), JSON.stringify({
  date: axe.timestamp.slice(0, 10), axe: axe.testEngine.version, page: "docs/index.html",
  passed: axe.passes.length, incomplete: axe.incomplete.map((v) => v.id), violations,
}, null, 2) + "\n");
console.log("axe violations:", JSON.stringify(violations));
check(!violations.some((v) => v.impact === "serious" || v.impact === "critical"), "no serious axe issues");

const visible = () => page.locator(".scene:not(.hidden)").count();
const focusByTab = async (id) => {
  for (let i = 0; i < 15; i++) {
    await page.keyboard.press("Tab");
    if (await page.evaluate((id) => document.activeElement.id === id, id)) return true;
  }
  return false;
};
check(await focusByTab("replay"), "replay button reachable by keyboard");
check(await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle === "solid"), "focus is visible");
await page.keyboard.press("Tab");
await page.keyboard.press("Enter");
check((await visible()) === 1, "next step works from the keyboard");
await page.keyboard.press("Shift+Tab");
await page.keyboard.press("Enter");
check((await visible()) === 4, "reduced motion shows the whole run at once");
check((await page.locator(".pass").count()) === 0, "no glow under reduced motion");
await browser.close();

// Lighthouse with the installed Chrome. Set CHROME_PATH to pick another.
const require = createRequire(import.meta.url);
const cli = join(require.resolve("lighthouse/package.json"), "../cli/index.js");
// Not the blocking form: this process is also the web server Lighthouse reads.
const { stdout } = await promisify(execFile)("node", [cli, url, "--output=json", "--quiet",
  "--chrome-flags=--headless=new --no-sandbox"], { maxBuffer: 64 * 1024 * 1024, timeout: 180000 });
const report = JSON.parse(stdout);
const scores = Object.fromEntries(Object.values(report.categories).map((c) => [c.title, Math.round(c.score * 100)]));
writeFileSync(join(out, "lighthouse.json"), JSON.stringify({
  date: report.fetchTime.slice(0, 10), lighthouse: report.lighthouseVersion, form: report.configSettings.formFactor, scores,
}, null, 2) + "\n");
console.log("lighthouse:", JSON.stringify(scores));
server.close();
