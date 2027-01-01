import { spawn } from "node:child_process";
import { accessSync, constants, existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

function fail(message) {
  throw new Error(message);
}

function isExec(path) {
  try {
    accessSync(path, constants.X_OK);
    return statSync(path).isFile();
  } catch {
    return false;
  }
}

export function chromeBin() {
  const names = [
    process.env.CHROME_BIN,
    process.env.CHROME_PATH,
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/opt/google/chrome/chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/local/share/chromium/chrome-linux/chrome",
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "chrome",
  ].filter(Boolean);
  for (const name of names) {
    if (name.includes("/")) {
      if (isExec(name)) return name;
      continue;
    }
    for (const dir of (process.env.PATH || "/usr/bin:/bin").split(":")) {
      const candidate = join(dir, name);
      if (isExec(candidate)) return candidate;
    }
  }
  fail("no Chrome or Chromium binary found");
}

export class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.next = 0;
    this.pending = new Map();
    this.listeners = [];
    ws.addEventListener("message", (event) => {
      const msg = JSON.parse(event.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message || "cdp error"));
        else resolve(msg.result);
        return;
      }
      if (msg.method) {
        for (const listener of this.listeners) listener(msg);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.next;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
    });
  }
  waitFor(method, predicate, timeoutMs) {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.listeners = this.listeners.filter((item) => item !== onEvent);
        reject(new Error(method + " timed out"));
      }, timeoutMs);
      const onEvent = (msg) => {
        if (msg.method === method && predicate(msg.params || {})) {
          clearTimeout(timer);
          this.listeners = this.listeners.filter((item) => item !== onEvent);
          resolve(msg.params || {});
        }
      };
      this.listeners.push(onEvent);
    });
  }
}

export async function debugPortFrom(userDir, chrome, chromeLog, timeoutMs = 15000) {
  const marker = join(userDir, "DevToolsActivePort");
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (chrome.exitCode !== null) {
      throw new Error("chrome exited " + chrome.exitCode + (chromeLog() ? ": " + chromeLog() : ""));
    }
    if (existsSync(marker)) {
      const port = Number(readFileSync(marker, "utf8").split("\n")[0]);
      if (port) return port;
    }
    await delay(50);
  }
  throw new Error("chrome did not publish a debug port" + (chromeLog() ? ": " + chromeLog() : ""));
}

export async function connect(port, chrome, chromeLog) {
  for (let i = 0; i < 100; i++) {
    if (chrome.exitCode !== null) {
      throw new Error("chrome exited " + chrome.exitCode + (chromeLog() ? ": " + chromeLog() : ""));
    }
    try {
      const info = await fetch("http://127.0.0.1:" + port + "/json/list").then((r) => r.json());
      const page = info.find((item) => item.type === "page") || info[0];
      if (page && page.webSocketDebuggerUrl) {
        const ws = new WebSocket(page.webSocketDebuggerUrl);
        await new Promise((resolve, reject) => {
          ws.addEventListener("open", resolve);
          ws.addEventListener("error", reject);
        });
        return { ws, cdp: new Cdp(ws) };
      }
    } catch {
      await delay(150);
    }
  }
  throw new Error("chrome did not start" + (chromeLog() ? ": " + chromeLog() : ""));
}

export async function setViewport(cdp, width, height) {
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: 1,
    mobile: width < 500,
  });
}

let loadedUrl = "about:blank";
let navDepth = 0;

export function resetNav() {
  loadedUrl = "about:blank";
  navDepth = 0;
}

export function navInFlight() {
  return navDepth > 0;
}

export function shouldRetryAborted(diag, origin) {
  if (!diag || !Array.isArray(diag.failed) || !origin) return false;
  const hits = diag.hits || [];
  return diag.failed.some((item) => {
    if (!item || item.error !== "net::ERR_ABORTED" || item.navInFlight) return false;
    if (!item.url || !item.url.startsWith(origin)) return false;
    let path = item.url;
    try {
      const parsed = new URL(item.url);
      path = parsed.pathname + parsed.search;
    } catch {
      return false;
    }
    return !hits.some((hit) => hit && (hit.url === path || hit.url === item.url));
  });
}

export async function goto(cdp, url) {
  const waitLoad = () => cdp.waitFor("Page.loadEventFired", () => true, 15000);
  navDepth += 1;
  try {
    if (loadedUrl === url) {
      const loaded = waitLoad();
      await cdp.send("Page.reload", { ignoreCache: true });
      await loaded;
      return;
    }
    if (loadedUrl !== "about:blank") {
      const blanked = waitLoad();
      const blank = await cdp.send("Page.navigate", { url: "about:blank" });
      if (blank.errorText) fail("navigate failed: " + blank.errorText);
      await blanked;
      loadedUrl = "about:blank";
    }
    const loaded = waitLoad();
    const nav = await cdp.send("Page.navigate", { url });
    if (nav.errorText) fail("navigate failed: " + nav.errorText);
    await loaded;
    loadedUrl = url;
  } finally {
    navDepth = Math.max(0, navDepth - 1);
  }
}

export function spawnChrome(bin, userDir, { detached = true } = {}) {
  let chromeErr = "";
  const chrome = spawn(
    bin,
    [
      "--headless=new",
      "--disable-gpu",
      "--no-sandbox",
      "--disable-dev-shm-usage",
      "--disable-background-timer-throttling",
      "--disable-renderer-backgrounding",
      "--disable-backgrounding-occluded-windows",
      "--disable-ipc-flooding-protection",
      "--no-first-run",
      "--no-default-browser-check",
      "--remote-debugging-address=127.0.0.1",
      "--remote-allow-origins=*",
      "--remote-debugging-port=0",
      "--user-data-dir=" + userDir,
      "about:blank",
    ],
    { stdio: ["ignore", "ignore", "pipe"], detached },
  );
  chrome.stderr.on("data", (chunk) => {
    chromeErr += chunk.toString();
    if (chromeErr.length > 4000) chromeErr = chromeErr.slice(-4000);
  });
  chrome.on("error", (err) => {
    chromeErr += (chromeErr ? "\n" : "") + (err && err.message ? err.message : String(err));
  });
  const chromeLog = () => (bin + (chromeErr.trim() ? " " + chromeErr.trim() : "")).trim();
  return { chrome, chromeLog };
}

function childPids(pid) {
  const kids = [];
  let entries = [];
  try {
    entries = readdirSync("/proc");
  } catch {
    return kids;
  }
  for (const name of entries) {
    if (!/^\d+$/.test(name)) continue;
    try {
      const stat = readFileSync("/proc/" + name + "/stat", "utf8");
      const close = stat.lastIndexOf(")");
      const ppid = Number(stat.slice(close + 2).split(" ")[1]);
      if (ppid === pid) kids.push(Number(name));
    } catch {
      // Process exited while we scanned.
    }
  }
  return kids;
}

function killTree(pid) {
  for (const child of childPids(pid)) killTree(child);
  try {
    process.kill(pid, "SIGKILL");
  } catch {
    // Already gone.
  }
}

export async function killChrome(chrome) {
  const exited = new Promise((resolveExit) => {
    if (chrome.exitCode !== null) resolveExit();
    else chrome.once("exit", resolveExit);
  });
  try {
    process.kill(-chrome.pid, "SIGKILL");
  } catch {
    killTree(chrome.pid);
  }
  killTree(chrome.pid);
  await Promise.race([exited, delay(2000)]);
}

export async function evaluate(cdp, expression) {
  const result = await cdp.send("Runtime.evaluate", {
    expression,
    returnByValue: true,
    awaitPromise: true,
  });
  if (result.exceptionDetails) {
    throw new Error(result.exceptionDetails.text || "evaluate failed");
  }
  return result.result.value;
}

export async function waitForNetworkIdle(pending, { idleMs = 500, capMs = 3000 } = {}) {
  const deadline = Date.now() + capMs;
  let idleSince = pending.size === 0 ? Date.now() : null;
  while (Date.now() < deadline) {
    if (pending.size === 0) {
      if (idleSince == null) idleSince = Date.now();
      if (Date.now() - idleSince >= idleMs) return;
    } else {
      idleSince = null;
    }
    await delay(50);
  }
}

export async function captureScreenshot(cdp) {
  const shot = await cdp.send("Page.captureScreenshot", {
    format: "png",
    fromSurface: true,
  });
  if (!shot || !shot.data) fail("chrome screenshot failed");
  return shot.data;
}
