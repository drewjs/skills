import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  captureScreenshot,
  chromeBin,
  connect,
  debugPortFrom,
  evaluate,
  goto,
  killChrome,
  navInFlight,
  resetNav,
  setViewport,
  shouldRetryAborted,
  spawnChrome,
  waitForNetworkIdle,
} from "./chrome_cdp.mjs";

const SIZES = [
  ["desktop", 1280, 800],
  ["mobile", 390, 844],
];

function fail(message) {
  throw new Error(message);
}

function captureTimeoutMs() {
  const raw = (process.env.PREVIEW_CHECK_TIMEOUT || "").trim();
  if (!raw) return 30000;
  const value = Number(raw);
  if (!Number.isFinite(value) || value <= 0) fail("PREVIEW_CHECK_TIMEOUT must be positive");
  return value * 1000;
}

async function captureOnce(url, outDir, timeoutMs) {
  resetNav();
  const userDir = mkdtempSync(join(tmpdir(), "preview-chrome-"));
  const bin = chromeBin();
  const { chrome, chromeLog } = spawnChrome(bin, userDir, { detached: false });
  const origin = new URL(url).origin;
  const failed = [];
  const pending = new Map();
  try {
    const debugPort = await debugPortFrom(userDir, chrome, chromeLog, timeoutMs);
    const { ws, cdp } = await connect(debugPort, chrome, chromeLog);
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Network.enable");
    cdp.listeners.push((msg) => {
      const p = msg.params || {};
      if (msg.method === "Network.requestWillBeSent") {
        pending.set(p.requestId, { url: p.request && p.request.url, type: p.type });
      } else if (msg.method === "Network.loadingFinished") {
        pending.delete(p.requestId);
      } else if (msg.method === "Network.loadingFailed") {
        failed.push({
          url: (pending.get(p.requestId) || {}).url,
          error: p.errorText,
          canceled: p.canceled,
          navInFlight: navInFlight(),
        });
        pending.delete(p.requestId);
      }
    });
    const paths = [];
    for (const [name, width, height] of SIZES) {
      await setViewport(cdp, width, height);
      await goto(cdp, url);
      await waitForNetworkIdle(pending);
      const dest = join(outDir, name + ".png");
      writeFileSync(dest, Buffer.from(await captureScreenshot(cdp), "base64"));
      if ((process.env.PREVIEW_CHECK_DUMP_TEXT || "").trim() === "1") {
        const text = await evaluate(cdp, "document.body ? document.body.innerText : ''");
        writeFileSync(join(outDir, name + ".txt"), String(text || ""));
      }
      paths.push(dest);
    }
    ws.close();
    return paths;
  } catch (err) {
    const wrapped = new Error(err && err.message ? err.message : String(err));
    wrapped.retryAborted = shouldRetryAborted({ failed, hits: [] }, origin);
    throw wrapped;
  } finally {
    await killChrome(chrome);
    rmSync(userDir, { recursive: true, force: true });
  }
}

async function main() {
  const url = process.argv[2];
  const outDir = process.argv[3];
  if (!url || !outDir) fail("usage: preview_check.mjs <url> <out-dir>");
  const timeoutMs = captureTimeoutMs();
  let lastError = null;
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const paths = await captureOnce(url, outDir, timeoutMs);
      process.stdout.write(paths[0] + "\n" + paths[1] + "\n");
      return;
    } catch (err) {
      lastError = err;
      if (attempt === 0 && err && err.retryAborted) continue;
      throw err;
    }
  }
  throw lastError;
}

main().catch((err) => {
  console.error("error: " + (err && err.message ? err.message : String(err)));
  process.exitCode = 1;
});
