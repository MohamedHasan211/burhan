/**
 * browser.mjs -- drive the Burhan window with real clicks and record what happened.
 *
 * This is the "every control exercised by hand" evidence: it opens the page in a real
 * browser, clicks each control, asserts what the page shows afterwards, and writes a
 * screenshot per step. Nothing in the tool needs this file; it is development evidence.
 *
 * Setup, on any of Windows, macOS or Linux:
 *   1. Node 18 or newer  (node --version)
 *   2. Chrome, Chromium or Edge installed  (found automatically, see below)
 *   3. puppeteer-core, installed next to this repository's files:
 *        npm install --no-save puppeteer-core
 *      "next to" means a node_modules folder in the folder above tests/ -- the folder
 *      you are in when you run the command below. --no-save keeps it out of any
 *      package.json, and .gitignore keeps node_modules out of the repository.
 *
 * Run, with the window's server already open (python burhan_ui.py --no-browser, or
 * python burhan.py ui, which prints its URL):
 *
 *   node tests/browser.mjs <url> [screenshot-dir]
 *
 *   <url>            the address the window printed, token included:
 *                    http://127.0.0.1:8788/?k=<token>
 *   [screenshot-dir] where the PNGs and log.txt go. Default: a fresh folder under the
 *                    operating system's temporary directory, so nothing lands in the
 *                    repository. Nothing is written inside the repository by default.
 *
 * The browser is found in this order, and the first one that exists is used:
 *   $BURHAN_BROWSER, then $PUPPETEER_EXECUTABLE_PATH, then $CHROME_PATH, then the
 *   usual install locations for this operating system, then PATH.
 *
 * Exit status: 0 all steps passed, 1 a step failed, 2 setup is missing (the message
 * says which piece).
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

// ---------------------------------------------------------------- arguments
const args = process.argv.slice(2);
if (args[0] === "--help" || args[0] === "-h") {
  console.log("usage: node tests/browser.mjs <url> [screenshot-dir] [--no-update]");
  console.log("  <url> is the one the window printed, token included.");
  console.log("  --no-update skips the Update button, for a machine that must not");
  console.log("  install anything: every other control is still exercised.");
  process.exit(0);
}
const skipUpdate = args.includes("--no-update");
const URL_ = args.find((a) => !a.startsWith("--"));
if (!URL_) {
  console.error("usage: node tests/browser.mjs <url> [screenshot-dir] [--no-update]");
  console.error("  <url> is the one the window printed, token included:");
  console.error("  http://127.0.0.1:8788/?k=<token>");
  process.exit(2);
}

// ---------------------------------------------------------------- setup checks
let puppeteer;
try {
  // Ordinary package resolution: tests/ -> repository folder -> node_modules.
  puppeteer = (await import("puppeteer-core")).default;
} catch (err) {
  console.error("puppeteer-core is not installed for this folder.");
  console.error("Install it with:  npm install --no-save puppeteer-core");
  console.error("(run that in the folder above tests/, the one holding burhan.py)");
  console.error("Underlying error: " + err.message);
  process.exit(2);
}

const BROWSER_ENV = ["BURHAN_BROWSER", "PUPPETEER_EXECUTABLE_PATH", "CHROME_PATH"];
const BROWSER_NAMES = [
  "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome",
  "msedge", "microsoft-edge", "brave-browser",
];

function browserCandidates() {
  const found = [];
  const fromEnv = BROWSER_ENV.map((name) => process.env[name]).find(Boolean);
  if (fromEnv) found.push(fromEnv);

  if (process.platform === "win32") {
    const roots = [process.env.PROGRAMFILES, process.env["PROGRAMFILES(X86)"],
                   process.env.LOCALAPPDATA].filter(Boolean);
    for (const root of roots) {
      found.push(path.join(root, "Google", "Chrome", "Application", "chrome.exe"));
      found.push(path.join(root, "Microsoft", "Edge", "Application", "msedge.exe"));
      found.push(path.join(root, "Chromium", "Application", "chrome.exe"));
      found.push(path.join(root, "BraveSoftware", "Brave-Browser", "Application", "brave.exe"));
    }
  } else if (process.platform === "darwin") {
    found.push("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome");
    found.push("/Applications/Chromium.app/Contents/MacOS/Chromium");
    found.push("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge");
    found.push("/Applications/Brave Browser.app/Contents/MacOS/Brave Browser");
  } else {
    for (const dir of ["/usr/bin", "/usr/local/bin", "/snap/bin", "/opt/google/chrome",
                       "/opt/chromium", "/usr/lib/chromium"]) {
      for (const name of ["google-chrome", "google-chrome-stable", "chromium",
                          "chromium-browser", "chrome"]) {
        found.push(path.join(dir, name));
      }
    }
  }

  for (const dir of (process.env.PATH || "").split(path.delimiter)) {
    if (!dir) continue;
    for (const name of BROWSER_NAMES) {
      found.push(path.join(dir, name));
      if (process.platform === "win32") found.push(path.join(dir, name + ".exe"));
    }
  }
  return [...new Set(found)];
}

function findBrowser() {
  for (const candidate of browserCandidates()) {
    try {
      if (fs.statSync(candidate).isFile()) return candidate;
    } catch {
      // not there; try the next one
    }
  }
  return null;
}

const executablePath = findBrowser();
if (!executablePath) {
  console.error("No Chrome, Chromium or Edge was found on this machine.");
  console.error("Install one, or point at it directly:");
  console.error("  BURHAN_BROWSER=/path/to/chrome node tests/browser.mjs <url>");
  console.error("Looked in: " + browserCandidates().slice(0, 8).join(", ") + " ...");
  process.exit(2);
}

// ---------------------------------------------------------------- arguments

const stamp = new Date().toISOString().replace(/[:.]/g, "-").replace("Z", "");
const dirArg = args.slice(args.indexOf(URL_) + 1).find((a) => !a.startsWith("--"));
const SHOTS = path.resolve(dirArg || path.join(os.tmpdir(), "burhan-shots-" + stamp));
fs.mkdirSync(SHOTS, { recursive: true });

// The screenshots and the log are evidence, never part of the tool. Say so if someone
// points the output at the repository, because a stray PNG there would get committed.
const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const insideRepo = !path.relative(repoRoot, SHOTS).startsWith("..");
if (insideRepo) {
  console.log("note: the screenshot folder is inside the repository; it is ignored by");
  console.log("      .gitignore, but a folder under the system temp directory is tidier.");
}

const log = [];
const say = (text) => { console.log(text); log.push(text); };
const fail = (text) => { console.error("FAILED: " + text); process.exitCode = 1; throw new Error(text); };

say("browser: " + executablePath);
say("url: " + URL_);
say("screenshots: " + SHOTS);

const browser = await puppeteer.launch({
  executablePath,
  headless: "new",
  args: ["--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--window-size=1400,1000"],
  defaultViewport: { width: 1400, height: 1000 },
});

const page = await browser.newPage();
page.on("pageerror", (e) => say("  page error: " + e.message));
page.on("dialog", async (d) => { say("  dialog: " + d.message()); await d.accept(); });

async function shot(name) {
  await page.screenshot({ path: path.join(SHOTS, name + ".png"), fullPage: false });
  say(`  screenshot ${name}.png`);
}
const text = () => page.evaluate(() => document.body.innerText);
const waitFor = async (needle, timeout = 8000) => {
  await page.waitForFunction((n) => document.body.innerText.includes(n), { timeout }, needle);
};
const settle = (ms = 450) => new Promise((r) => setTimeout(r, ms));

say("1. opening the window");
await page.goto(URL_, { waitUntil: "networkidle2" });
await page.waitForSelector("#metric-inputs input");
say("  title: " + (await page.title()));
await shot("01-empty");

say("2. adding a record through the form");
await page.$eval("#f-date", (e) => { e.value = "2026-12-01"; });
await page.type("#f-platform", "tiktok");
await page.$eval("#in-reach", (e) => { e.value = "1820"; });
await page.$eval("#in-likes", (e) => { e.value = "38"; });
await page.$eval("#in-sessions", (e) => { e.value = "120"; });
await page.$eval("#in-bookings", (e) => { e.value = "4"; });
await page.click("#btn-add");
await waitFor("Record added");
say("  status: Record added; records on the page: " +
    (await page.$$eval("#records tbody tr", (rows) => rows.length)));
await shot("02-first-record");

say("3. adding eleven more through the same API the form uses");
await page.evaluate(async () => {
  const k = new URLSearchParams(location.search).get("k");
  for (let i = 2; i <= 12; i++) {
    await fetch("/api/add?k=" + k, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        date: "2026-12-" + String(i).padStart(2, "0"), platform: i % 4 === 0 ? "facebook" : "tiktok",
        values: { reach: 1820 + i * 70, likes: 38 + i * 3, sessions: 120 + i * 5,
                  bookings: 4 + (i % 3), saves: 9 + i },
      }),
    });
  }
});
await page.reload({ waitUntil: "networkidle2" });
await page.waitForSelector("#metric-chips button");
say("  records now: " + (await page.$$eval("#records tbody tr", (r) => r.length)) + " shown");

say("4. choosing a metric");
await page.click('#metric-chips button[data-metric="reach"]');
await page.waitForSelector(".card");
const cards = await page.$$eval(".card", (els) => els.map((e) => e.querySelector("h3").innerText + " [" +
  e.querySelector(".chip").innerText + "]"));
say("  cards: " + cards.join(" | "));
if (cards.length < 4) fail("expected several judgment cards, got " + cards.length);
const groups = await page.$$eval("h2.group", (hs) => hs.map((h) => h.innerText));
say("  sections on the page: " + groups.join(" | "));
if (!groups.some((g) => g.includes("tiktok"))) fail("no per-platform section for tiktok");
if (!groups.some((g) => g.includes("facebook"))) fail("no per-platform section for facebook");
if (!groups.some((g) => g.includes("Across platforms"))) fail("the platforms are never compared");
const trendTexts = await page.$$eval(".card", (els) => els.filter((e) =>
  e.querySelector("h3") && e.querySelector("h3").innerText === "Trend").map((e) => e.innerText));
say("  trend cards: " + trendTexts.length);
for (const t of trendTexts) {
  const counts = [...t.matchAll(/Across (\d+) records|(\d+) records cannot/g)].map((m) => m[1] || m[2]);
  say("    trend card says: " + t.split("\n").slice(1, 3).join(" / ").slice(0, 120));
  if (!counts.length) fail("a trend card that does not state its own count");
}
await settle();
await shot("03-judgments");

say("5. opening a calculation by clicking a number");
const numbers = await page.$$eval(".card a.n", (as) => as.map((a) => a.innerText));
say("  clickable numbers on the cards: " + numbers.slice(0, 6).join(" | "));
const handle = await page.evaluateHandle(() =>
  Array.from(document.querySelectorAll(".card a.n")).find((a) => /\d\.\d/.test(a.innerText)));
if (!handle || !(await handle.asElement())) fail("no decimal number to click");
await handle.asElement().click();
await page.waitForSelector("#drawer.open");
await new Promise((r) => setTimeout(r, 350));
const drawer = await page.evaluate(() => ({
  title: document.getElementById("drawer-title").innerText,
  body: document.getElementById("drawer-body").innerText,
}));
say("  drawer opened on: " + drawer.title);
say("  drawer text: " + drawer.body.replace(/\n+/g, " / ").slice(0, 220));
if (!drawer.body.includes("=")) fail("the drawer does not show the arithmetic");
if (!/c\d+/.test(drawer.body)) fail("the drawer does not name the calculation id");
await shot("04-calculation");
await page.click("#drawer-close");

say("6. switching platform");
const beforeSwitch = await page.evaluate(() => ({
  drawerOpen: document.getElementById("drawer").classList.contains("open"),
  drawerText: document.getElementById("drawer-body").innerText.replace(/\s+/g, " ").slice(0, 60),
}));
say("  drawer before the switch: open=" + beforeSwitch.drawerOpen + " text=" + beforeSwitch.drawerText);
if (beforeSwitch.drawerOpen) fail("the drawer was still open before the switch");
await page.click('#platform-chips button[data-platform="facebook"]');
await page.waitForFunction(() => document.querySelectorAll(".group-block").length >= 1);
await settle();
const afterSwitch = await page.evaluate(() => ({
  open: document.getElementById("drawer").classList.contains("open"),
  headings: Array.from(document.querySelectorAll("h2.group")).map((h) => h.innerText),
}));
say("  after the switch: drawer open=" + afterSwitch.open + ", sections=" + afterSwitch.headings.join(" | "));
if (afterSwitch.open) fail("the drawer stayed open across a platform change");
await shot("05-platform");

// the number in the drawer must be the number he clicked, from the platform on screen
await page.evaluate(() => {
  const block = Array.from(document.querySelectorAll(".group-block"))
    .find((b) => b.dataset.group.includes("facebook"));
  const number = Array.from(block.querySelectorAll("a.n")).find((a) => /\d\.\d/.test(a.innerText));
  number.click();
});
await page.waitForSelector("#drawer.open");
await settle(400);
const drawer2 = await page.evaluate(() => ({
  title: document.getElementById("drawer-title").innerText,
  body: document.getElementById("drawer-body").innerText.replace(/\s+/g, " "),
}));
const clicked = await page.evaluate(() => {
  const block = Array.from(document.querySelectorAll(".group-block"))
    .find((b) => b.dataset.group.includes("facebook"));
  return Array.from(block.querySelectorAll("a.n")).map((a) => a.innerText);
});
const shown = drawer2.body.split(" ")[0];
say("  drawer on facebook: " + drawer2.title);
say("  clicked " + shown + ", numbers in that block: " + clicked.slice(0, 6).join(" | "));
if (!drawer2.title.includes("facebook")) fail("the drawer does not name its platform: " + drawer2.title);
if (!clicked.some((c) => c.split(" ")[0] === shown)) {
  fail("the drawer shows " + shown + " which is not one of the facebook block's numbers");
}
await shot("06-drawer-facebook");
await page.click("#drawer-close");
await page.click('#platform-chips button[data-platform=""]');
await settle();

say("7. settings");
await page.click("#btn-settings");
await page.waitForSelector("#settings-panel.open");
await page.$eval("#s-alpha", (e) => { e.value = "0.01"; });
await page.click("#s-save");
await waitFor("Settings saved");
say("  alpha saved: " + (await page.evaluate(async () => {
  const k = new URLSearchParams(location.search).get("k");
  const r = await fetch("/api/state?k=" + k); return (await r.json()).settings.alpha;
})));
await shot("06-settings");

if (skipUpdate) {
  // --no-update: everything except the one control that would talk to a real update
  // source. This is how the click-through runs on a machine where installing a newer
  // version is not the point, or not allowed.
  say("8. update: skipped (--no-update)");
} else {
say("8. update: check, then install");
await page.click("#btn-update");
await page.waitForSelector("#update-panel.open");
await waitFor("available");
say("  update panel: " + (await page.$eval("#update-body", (e) => e.innerText)).replace(/\n/g, " "));
await shot("07-update-available");
await page.click("#u-apply");
await waitFor("Updated to", 60000);
say("  update result: " + (await page.$eval("#update-body", (e) => e.innerText)).replace(/\n/g, " "));
await shot("08-updated");
await page.click('#update-panel [data-close="update-panel"]');
}

say("9. reading a pasted CSV");
await page.click("#btn-import");
await page.waitForSelector("#import-panel.open");
await page.type("#import-text", "date,platform,reach,likes\n2026-12-20,tiktok,2810,74\n");
await page.click("#i-go");
await waitFor("Read 1 record");
say("  records after import: " + (await page.$$eval("#records tbody tr", (r) => r.length)));

say("10. deleting a record");
const before = await page.$$eval("#records tbody tr", (r) => r.length);
await page.click("#records tbody tr:first-child .del");
await waitFor("Record deleted");
const after = await page.$$eval("#records tbody tr", (r) => r.length);
say("  records before " + before + ", after " + after);
if (after >= before) fail("the record was not deleted");

say("11. the report");
const pagesBefore = await browser.pages();
await page.click("#btn-report");
await new Promise((r) => setTimeout(r, 1500));
const pages = await browser.pages();
const report = pages.find((p) => p.url().includes("/report"));
if (!report) fail("the report did not open");
await report.bringToFront();
await report.waitForSelector("main");
const reportText = await report.evaluate(() => document.body.innerText);
if (!reportText.includes("Every calculation on this page")) fail("the report is missing its calculations section");
say("  report opened, calculations section present, length " + reportText.length);
await report.screenshot({ path: path.join(SHOTS, "09-report.png") });
say("  screenshot 09-report.png");
await report.close();
await page.bringToFront();

say("12. quitting");
await page.click("#btn-quit");
await waitFor("Burhan is closed");
say("  window closed: " + (await text()).includes("Burhan is closed"));

await browser.close();
fs.writeFileSync(path.join(SHOTS, "log.txt"), log.join("\n") + "\n");
console.log("\nall controls exercised");
console.log("screenshots and log: " + SHOTS);
