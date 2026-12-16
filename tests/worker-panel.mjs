/**
 * worker-panel.mjs -- drive the background-worker panel in a real browser.
 *
 * Two modes, because the point of the worker is what happens between them:
 *
 *   node tests/worker-panel.mjs start <url> <folder> <screenshot-dir>
 *       opens the window, sets the folder, clicks Start the worker, waits until the
 *       panel says running, screenshots the panel, then clicks Quit.
 *
 *   node tests/worker-panel.mjs after <url> <screenshot-dir>
 *       opens the window again, waits until the last attempt shows a file that was read,
 *       screenshots the panel, then clicks Stop it and waits until the panel says stopped.
 *
 *   node tests/worker-panel.mjs respawn <url> <screenshot-dir>
 *       opens the window after the worker was killed under it, waits until the panel shows
 *       the "Earlier: " sentence, and prints that sentence as the panel renders it.
 *
 * Needs puppeteer-core next to the tool's files (`npm install --no-save puppeteer-core`)
 * and a Chrome, Chromium or Edge to drive. Exit 0 when every step happened, 1 when one
 * did not, 2 when the setup is missing.
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const args = process.argv.slice(2);
const mode = args[0];
if (!mode || !["start", "after", "respawn"].includes(mode)) {
  console.error("usage: node tests/worker-panel.mjs start|after|respawn <url> [folder] [screenshot-dir]");
  process.exit(2);
}

let puppeteer;
try {
  puppeteer = (await import("puppeteer-core")).default;
} catch (err) {
  console.error("puppeteer-core is not installed for this folder: " + err.message);
  console.error("Install it with:  npm install --no-save puppeteer-core");
  process.exit(2);
}

function browserCandidates() {
  const found = [];
  for (const name of ["BURHAN_BROWSER", "PUPPETEER_EXECUTABLE_PATH", "CHROME_PATH"]) {
    if (process.env[name]) found.push(process.env[name]);
  }
  if (process.platform === "win32") {
    for (const root of [process.env.PROGRAMFILES, process.env["PROGRAMFILES(X86)"],
                        process.env.LOCALAPPDATA].filter(Boolean)) {
      found.push(path.join(root, "Google", "Chrome", "Application", "chrome.exe"));
      found.push(path.join(root, "Microsoft", "Edge", "Application", "msedge.exe"));
    }
  } else if (process.platform === "darwin") {
    found.push("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome");
    found.push("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge");
  } else {
    for (const dir of ["/usr/bin", "/usr/local/bin", "/snap/bin", "/opt/google/chrome"]) {
      for (const name of ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]) {
        found.push(path.join(dir, name));
      }
    }
  }
  for (const dir of (process.env.PATH || "").split(path.delimiter)) {
    if (!dir) continue;
    for (const name of ["google-chrome", "chromium", "chrome", "msedge"]) {
      found.push(path.join(dir, name));
      if (process.platform === "win32") found.push(path.join(dir, name + ".exe"));
    }
  }
  for (const candidate of found) {
    try {
      if (fs.statSync(candidate).isFile()) return candidate;
    } catch { /* try the next one */ }
  }
  return null;
}

const executablePath = browserCandidates();
if (!executablePath) {
  console.error("No Chrome, Chromium or Edge was found. Set BURHAN_BROWSER to one.");
  process.exit(2);
}

const url = args[1];
const folder = mode === "start" ? args[2] : "";
const shots = path.resolve(mode === "start" ? (args[3] || path.join(os.tmpdir(), "burhan-worker-shots"))
                                           : (args[2] || path.join(os.tmpdir(), "burhan-worker-shots")));
if (!url) {
  console.error("the window's url is required, token included");
  process.exit(2);
}
fs.mkdirSync(shots, { recursive: true });

const browser = await puppeteer.launch({
  executablePath, headless: "new",
  args: ["--no-sandbox", "--disable-gpu", "--hide-scrollbars"],
  defaultViewport: { width: 1250, height: 1000 },
});
const page = await browser.newPage();
page.on("pageerror", (e) => console.log("  page error: " + e.message));
page.on("dialog", async (d) => { await d.accept(); });

const say = (t) => console.log(t);
const fail = (t) => { console.error("FAILED: " + t); process.exitCode = 1; throw new Error(t); };
const shot = async (name) => {
  await page.$eval("#worker-panel", (e) => e.scrollIntoView({ block: "start" }));
  await new Promise((r) => setTimeout(r, 400));
  await page.screenshot({ path: path.join(shots, name + ".png") });
  say("  screenshot " + name + ".png");
};
const panel = () => page.evaluate(() => ({
  state: document.getElementById("worker-state").textContent,
  sentence: document.getElementById("worker-sentence").textContent,
  history: document.getElementById("worker-history").textContent,
  startDisabled: document.getElementById("w-start").disabled,
  stopDisabled: document.getElementById("w-stop").disabled,
  blocks: Array.from(document.querySelectorAll("#worker-body .wblock"))
    .map((e) => e.innerText.replace(/\n+/g, " | ")),
}));

// ---------------------------------------------------------------- the run itself
//
// Every wait here is bounded and every step prints its name with the time, so a stall
// names the call that stalled instead of looking like a dead job. There is also a
// watchdog: whatever is running when it fires, the process ends with a line that says
// where it was. A panel that cannot start the worker in a given environment has to fail
// as a line, not as silence.

const WHERE = { at: "starting" };
const step = (name) => {
  WHERE.at = name;
  say("[" + new Date().toISOString().slice(11, 19) + "] " + name);
};
const WATCHDOG_SECONDS = Number(process.env.BURHAN_PANEL_TIMEOUT || 240);
const watchdog = setTimeout(async () => {
  console.error("FAILED: the panel step was still at \"" + WHERE.at + "\" after " +
                WATCHDOG_SECONDS + " seconds, so it was stopped.");
  try { await dumpEverything(); } catch (err) { console.error("  (and the dump failed: " + err.message + ")"); }
  process.exit(1);
}, WATCHDOG_SECONDS * 1000);

async function dumpEverything() {
  console.log("--- the panel, as it stands ---");
  try {
    const state = await Promise.race([
      panel(),
      new Promise((_r, reject) => setTimeout(() => reject(new Error("the page did not answer")), 10000)),
    ]);
    console.log("state: " + state.state);
    console.log("sentence: " + state.sentence);
    console.log("history: " + (state.history || "(none)"));
    for (const block of state.blocks) console.log("block: " + block.slice(0, 200));
  } catch (err) {
    console.log("could not read the panel: " + err.message);
  }
  const home = process.env.BURHAN_HOME;
  if (home) {
    const logPath = path.join(home, "worker.log");
    console.log("--- the worker log: " + logPath + " ---");
    try {
      const lines = fs.readFileSync(logPath, "utf8").trim().split("\n");
      for (const line of lines.slice(-15)) console.log(line);
      const respawn = lines.filter((line) => line.includes('"kind": "respawn"')).pop();
      console.log("respawn line: " + (respawn || "(none yet)"));
    } catch (err) {
      console.log("the worker log could not be read: " + err.message);
    }
  }
}

try {
  step("opening the window at " + url);
  await page.goto(url, { waitUntil: "domcontentloaded", timeout: 45000 });
  await page.waitForSelector("#worker-panel", { timeout: 30000 });

  if (mode === "start") {
    if (!folder) fail("no folder given for the worker");
    step("setting the folder and starting the worker from the panel");
    await page.$eval("#w-folder", (e, v) => { e.value = v; }, folder);
    await page.click("#w-start");
    await page.waitForFunction(
      () => document.getElementById("worker-state").textContent === "running",
      { timeout: 60000 });
    const first = await panel();
    say("  state: " + first.state + " | " + first.sentence);
    say("  history: " + (first.history || "(none)"));
    say("  start disabled: " + first.startDisabled + ", stop disabled: " + first.stopDisabled);
    if (!first.startDisabled || first.stopDisabled) {
      fail("the buttons do not follow the state while it runs");
    }
    step("screenshotting the panel");
    await shot("worker-panel-running");
    step("closing the window from the page; the worker is a separate process");
    await page.click("#btn-quit");
    await new Promise((r) => setTimeout(r, 1500));
    const closed = await page.evaluate(() => document.body.innerText);
    if (!closed.includes("Burhan is closed")) fail("the window did not close");
    say("  the window is closed");
  } else if (mode === "after") {
    step("opening the window again to read what the worker did while it was closed");
    await page.waitForFunction(() => {
      const blocks = document.querySelectorAll("#worker-body .wblock");
      return blocks.length >= 3 && /read/i.test(blocks[2].innerText);
    }, { timeout: 60000 });
    const after = await panel();
    say("  state: " + after.state + " | " + after.sentence);
    say("  history: " + (after.history || "(none)"));
    for (const block of after.blocks) say("  block: " + block.slice(0, 200));
    if (!/read/i.test(after.blocks[2] || "")) fail("the last attempt does not show a read");
    step("screenshotting the panel after the closed-window read");
    await shot("worker-panel-after-close");
    step("stopping the worker from the panel");
    await page.click("#w-stop");
    await page.waitForFunction(
      () => document.getElementById("worker-state").textContent === "stopped",
      { timeout: 60000 });
    await new Promise((r) => setTimeout(r, 1200));
    const stopped = await panel();
    say("  state: " + stopped.state + " | " + stopped.sentence);
    say("  history: " + (stopped.history || "(none)"));
    if (!/you stopped it from the window/i.test(stopped.sentence)) {
      fail("the stopped sentence does not name the window: " + stopped.sentence);
    }
    if (stopped.startDisabled || !stopped.stopDisabled) {
      fail("the buttons do not follow the state while it is stopped");
    }
    step("screenshotting the panel after the stop");
    await shot("worker-panel-stopped");
  } else {
    // The worker was killed under the window. What a person reads is the sentence that
    // begins "Earlier: ", so that sentence is what this prints -- the log line beside it
    // is evidence, but it is not what the panel says.
    step("opening the window to read what it says about the kill");
    await page.waitForFunction(
      () => /Earlier:/.test(document.getElementById("worker-history").textContent),
      { timeout: 60000 });
    const seen = await panel();
    say("  state: " + seen.state + " | " + seen.sentence);
    say("  history: " + (seen.history || "(none)"));
    const at = (seen.history || "").indexOf("Earlier:");
    if (at < 0) fail("the panel shows no Earlier: sentence after the kill");
    const earlier = seen.history.slice(at).trim();
    say("  earlier: " + earlier);
    if (!/code -?\d+/.test(earlier)) {
      fail("the Earlier: sentence carries no exit code: " + earlier);
    }
    step("screenshotting the panel after the kill");
    await shot("worker-panel-respawn");
    step("closing the window; the worker is a separate process and keeps running");
    await page.click("#btn-quit");
    await new Promise((r) => setTimeout(r, 1500));
    const closed = await page.evaluate(() => document.body.innerText);
    if (!closed.includes("Burhan is closed")) fail("the window did not close");
  }
  say("done: " + mode);
} catch (err) {
  console.error("FAILED at \"" + WHERE.at + "\": " + err.message);
  process.exitCode = 1;
  await dumpEverything();
} finally {
  clearTimeout(watchdog);
  step("closing the browser");
  await Promise.race([
    browser.close(),
    new Promise((r) => setTimeout(r, 15000)),
  ]);
  process.exit(process.exitCode || 0);
}
