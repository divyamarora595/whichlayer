// Takes the README screenshots. The real tool runs on a real pty, xterm.js is
// the terminal, and Playwright presses the keys. Linux only (needs tmux).
// Usage: node screenshots.mjs <output folder>
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const out = process.argv[2];
mkdirSync(out, { recursive: true });
const here = fileURLToPath(new URL(".", import.meta.url));
const xterm = join(here, "node_modules/@xterm/xterm");
const home = mkdtempSync(join(tmpdir(), "whichlayer-"));
const env = { PATH: process.env.PATH, HOME: home, TERM: "xterm-256color", LANG: "C.UTF-8", PS1: "$ " };

// tmux starts a login shell; keep its prompt plain and its PATH the same.
writeFileSync(join(home, ".bash_profile"), `PATH="${env.PATH}"\nPS1="$ "\n`);

const browser = await chromium.launch();

// One terminal window: a page with xterm.js wired to a shell on a pty.
async function open(kitty) {
  const page = await browser.newPage({ viewport: { width: 900, height: 700 }, deviceScaleFactor: 2 });
  await page.setContent('<body style="margin:0;background:#0b0d10"><div id="t" style="display:inline-block;padding:14px"></div>');
  await page.addStyleTag({ content: readFileSync(join(xterm, "css/xterm.css"), "utf8") });
  await page.addScriptTag({ content: readFileSync(join(xterm, "lib/xterm.js"), "utf8") });
  const shell = spawn("python3", [join(here, "bridge.py"), "bash", "--norc", "--noprofile"], { env, cwd: home });
  await page.exposeFunction("toPty", (data) => shell.stdin.write(data));
  await page.evaluate((kitty) => {
    window.term = new Terminal({
      cols: 92, rows: 34, fontSize: 15, fontFamily: "DejaVu Sans Mono, monospace",
      theme: { background: "#0b0d10", foreground: "#e8e6e3" },
      vtExtensions: { kittyKeyboard: kitty },
    });
    term.open(document.getElementById("t"));
    term.onData((data) => window.toPty(data));
    // The terminal's own key binding. Off until the fix is applied.
    window.bound = false;
    term.attachCustomKeyEventHandler((event) => {
      if (!window.bound || event.key !== "Enter" || !event.shiftKey) return true;
      event.preventDefault();
      if (event.type === "keydown") window.toPty("\x1b[13;2u");
      return false;
    });
    term.focus();
  }, kitty);
  let queue = Promise.resolve();
  shell.stdout.on("data", (chunk) => {
    const bytes = [...chunk];
    queue = queue.then(() => page.evaluate((b) => new Promise((done) => term.write(new Uint8Array(b), done)), bytes)).catch(() => {});
  });
  return { page, shell };
}

const screen = (page) => page.evaluate(() => {
  const buffer = term.buffer.active;
  let text = "";
  for (let i = 0; i < buffer.length; i++) {
    const line = buffer.getLine(i);
    text += (i && !line.isWrapped ? "\n" : "") + line.translateToString(true);
  }
  return text.trimEnd();
});

async function waitFor(page, pattern) {
  const end = Date.now() + 20000;
  while (!pattern.test(await screen(page))) {
    if (Date.now() > end) throw new Error(`no ${pattern} in:\n${await screen(page)}`);
    await page.waitForTimeout(100);
  }
}

async function type(page, command) {
  await page.keyboard.type(command);
  await page.keyboard.press("Enter");
  await page.waitForTimeout(400);
}

async function run(page, command = "whichlayer") {
  await type(page, "clear");
  await type(page, command);
  for (const step of [1, 2, 3]) {
    await waitFor(page, new RegExp(`Step ${step} of 3[^]*?q quits\\.`));
    await page.keyboard.press("Shift+Enter");
    await waitFor(page, new RegExp(`Step ${step} of 3[^]*?Got: `));
  }
  await waitFor(page, command.includes("--json") ? /\n\}\n/ : /Run again: [^]*\n\$/);
}

async function shot(page, name) {
  await page.waitForTimeout(300);
  await page.locator("#t").screenshot({ path: join(out, `${name}.png`) });
  writeFileSync(join(out, `${name}.txt`), (await screen(page)) + "\n");
}

// A terminal without the kitty protocol: Shift is gone before any program.
let t = await open(false);
await waitFor(t.page, /\$/);
await run(t.page);
await shot(t.page, "1-terminal-drops");
t.shell.kill();

// A terminal with the kitty protocol: correct outside tmux, lost inside.
t = await open(true);
await waitFor(t.page, /\$/);
await run(t.page);
await shot(t.page, "2-outside-pass");
// The status bar stays, so the picture shows it is tmux; the clock does not.
await type(t.page, "tmux new-session \\; set -g status-right ''");
await run(t.page);
await shot(t.page, "3-tmux-drops");

// Apply exactly the lines the tool printed, plus the terminal binding it asked for.
const printed = (await screen(t.page)).split("\n").map((l) => l.trim());
const settings = printed.filter((l) => /^set -(s|as) /.test(l));
if (!settings.length || !printed.some((l) => l.includes("ESC [13;2u"))) throw new Error("unexpected fix");
await type(t.page, "clear");
for (const line of settings) await type(t.page, `echo "${line}" >> ~/.tmux.conf`);
await t.page.evaluate(() => { window.bound = true; });
await type(t.page, "tmux source-file ~/.tmux.conf");
await type(t.page, "tmux detach");
await type(t.page, "clear");
await type(t.page, "cat ~/.tmux.conf");
await shot(t.page, "4-fix");
await type(t.page, "tmux attach");
await run(t.page);
await shot(t.page, "5-tmux-pass");
await run(t.page, "whichlayer --json");
await shot(t.page, "6-json");
await type(t.page, "tmux kill-server");
t.shell.kill();
await browser.close();
