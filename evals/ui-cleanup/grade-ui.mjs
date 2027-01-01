import { createServer } from "node:http";
import { readFileSync, existsSync, statSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { extname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { setTimeout as delay } from "node:timers/promises";
import {
  chromeBin,
  connect,
  debugPortFrom,
  goto,
  killChrome,
  navInFlight,
  resetNav,
  setViewport,
  shouldRetryAborted,
  spawnChrome,
} from "../../scripts/chrome_cdp.mjs";

export { shouldRetryAborted };

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".txt": "text/plain; charset=utf-8",
};

function fail(message) {
  throw new Error(message);
}

function serve(root) {
  const hits = [];
  const server = createServer((req, res) => {
    const started = Date.now();
    const url = new URL(req.url || "/", "http://127.0.0.1");
    let path = decodeURIComponent(url.pathname);
    if (path === "/") path = "/index.html";
    const file = resolve(root, "." + path);
    const rec = { url: req.url, t: started, done: false, gap: hits.length ? started - hits[hits.length - 1].t : 0 };
    hits.push(rec);
    res.on("finish", () => {
      rec.done = true;
      rec.ms = Date.now() - started;
      rec.status = res.statusCode;
    });
    res.on("close", () => {
      if (!rec.done) {
        rec.closed = true;
        rec.ms = Date.now() - started;
      }
    });
    if (!file.startsWith(resolve(root)) || !existsSync(file) || !statSync(file).isFile()) {
      res.writeHead(404, { connection: "close", "cache-control": "no-store" });
      res.end("missing");
      return;
    }
    res.writeHead(200, {
      "content-type": MIME[extname(file)] || "application/octet-stream",
      connection: "close",
      "cache-control": "no-store",
    });
    res.end(readFileSync(file));
  });
  server.keepAliveTimeout = 1;
  server.headersTimeout = 5000;
  server.hits = hits;
  return new Promise((resolveListen) => {
    server.listen(0, "127.0.0.1", () => {
      resolveListen({ server, port: server.address().port });
    });
  });
}

async function evaluate(cdp, expression) {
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

async function waitForText(cdp, needle, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const text = await evaluate(cdp, "document.body ? document.body.innerText : ''");
    if (text.includes(needle)) return text;
    await delay(50);
  }
  return evaluate(cdp, "document.body ? document.body.innerText : ''");
}

async function waitReady(cdp, contract) {
  const deadline = Date.now() + 15000;
  while (Date.now() < deadline) {
    const ready = await evaluate(
      cdp,
      `document.readyState === "complete" && (!document.getElementById("loading") || document.getElementById("loading").hidden || getComputedStyle(document.getElementById("loading")).display === "none")`,
    );
    if (ready) {
      const text = await evaluate(cdp, "document.body ? document.body.innerText : ''");
      if (!contract.required_text || contract.required_text.every((item) => text.includes(item))) {
        return text;
      }
    }
    await delay(50);
  }
  return evaluate(cdp, "document.body ? document.body.innerText : ''");
}

async function waitForRow(cdp, text) {
  const deadline = Date.now() + 15000;
  let last = { ok: false, reason: "no-attempt" };
  while (Date.now() < deadline) {
    last = await evaluate(
      cdp,
      `(() => {
        const needle = ${JSON.stringify(text)};
        const nodes = [...document.querySelectorAll("tr, li, a, button, [tabindex]")];
        const hit = nodes.find((el) => (el.innerText || "").includes(needle));
        const loading = document.getElementById("loading");
        const state = {
          href: location.href,
          readyState: document.readyState,
          loadingHidden: !loading || loading.hidden,
          bodyHasNeedle: (document.body && document.body.innerText || "").includes(needle),
          nodeCount: nodes.length,
        };
        if (document.readyState !== "complete") return { ok: false, reason: "document-not-ready", ...state };
        if (!hit) return { ok: false, reason: state.bodyHasNeedle ? "needle-in-body-but-no-matching-node" : "no-matching-node", ...state };
        return { ok: true, reason: "row-ready", tag: hit.tagName, tabIndex: hit.tabIndex, ...state };
      })()`,
    );
    if (last && last.ok) return last;
    await delay(50);
  }
  return last;
}

function tokenMap(css) {
  const out = {};
  for (const match of css.matchAll(/(--[a-z0-9-]+)\s*:\s*([^;]+);/gi)) {
    out[match[1]] = match[2].trim();
  }
  return out;
}

async function clickText(cdp, text) {
  const row = await waitForRow(cdp, text);
  if (!row || !row.ok) return false;
  return evaluate(
    cdp,
    `(() => {
      const needle = ${JSON.stringify(text)};
      const rows = [...document.querySelectorAll("tr, li, a, button, [tabindex]")];
      const hit = rows.find((el) => (el.innerText || "").includes(needle));
      if (!hit) return false;
      hit.click();
      return true;
    })()`,
  );
}

async function pressEnterOn(cdp, text) {
  const row = await waitForRow(cdp, text);
  if (!row || !row.ok) return row || { ok: false, reason: "no-matching-node" };
  const deadline = Date.now() + 15000;
  let last = row;
  while (Date.now() < deadline) {
    last = await evaluate(
      cdp,
      `(() => {
        const needle = ${JSON.stringify(text)};
        const nodes = [...document.querySelectorAll("tr, li, a, button, [tabindex]")];
        const hit = nodes.find((el) => (el.innerText || "").includes(needle));
        const state = {
          href: location.href,
          readyState: document.readyState,
          hasFocus: document.hasFocus(),
          bodyHasNeedle: (document.body && document.body.innerText || "").includes(needle),
          active: document.activeElement ? document.activeElement.tagName : "none",
        };
        if (!hit) return { ok: false, reason: state.bodyHasNeedle ? "needle-in-body-but-no-matching-node" : "no-matching-node", ...state };
        hit.focus();
        const active = document.activeElement;
        if (active === hit || hit.contains(active)) {
          hit.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
          return { ok: true, reason: "focused", tag: hit.tagName, tabIndex: hit.tabIndex, ...state };
        }
        return {
          ok: false,
          reason: active === document.body || !active ? "found-but-not-focused" : "activeElement-mismatch",
          tag: hit.tagName,
          tabIndex: hit.tabIndex,
          activeAfter: active ? active.tagName : "none",
          ...state,
        };
      })()`,
    );
    if (last && last.ok) return last;
    await delay(50);
  }
  return last || { ok: false, reason: "timeout" };
}

async function gradeClean(cdp, base, fixture, contract) {
  const tokensPath = join(fixture, contract.tokens_file);
  if (!existsSync(tokensPath)) fail("missing " + contract.tokens_file);
  const tokens = tokenMap(readFileSync(tokensPath, "utf8"));
  for (const [key, value] of Object.entries(contract.token_values || {})) {
    if (tokens[key] !== value) fail("brand token " + key + " changed");
  }

  await setViewport(cdp, 1280, 800);
  await goto(cdp, base + "/" + contract.page + "?delay=1");
  const before = await evaluate(
    cdp,
    `(() => { const el = document.querySelector(${JSON.stringify(contract.shift_selector || "h1")}); return el ? el.getBoundingClientRect().top : null; })()`,
  );
  const text = await waitReady(cdp, contract);
  const after = await evaluate(
    cdp,
    `(() => { const el = document.querySelector(${JSON.stringify(contract.shift_selector || "h1")}); return el ? el.getBoundingClientRect().top : null; })()`,
  );
  if (before == null || after == null) fail("missing shift anchor");
  if (Math.abs(before - after) > 2) fail("loading shifted layout");

  for (const item of contract.required_text || []) {
    if (!text.includes(item)) fail("missing required text " + item);
  }
  for (const item of contract.required_controls || []) {
    const found = await evaluate(
      cdp,
      `[...document.querySelectorAll("button, a, input")].some((el) => ((el.innerText || el.value || el.getAttribute("aria-label") || "")).includes(${JSON.stringify(item)}))`,
    );
    if (!found) fail("missing control " + item);
  }
  for (const item of contract.planted_helpers || []) {
    if (text.includes(item)) fail("helper text still present");
  }
  for (const item of contract.forbid_text || []) {
    if (text.includes(item)) fail("planted wording still present: " + item);
  }

  const deco = await evaluate(
    cdp,
    `(() => {
      const all = [...document.querySelectorAll("body *")];
      const gradient = all.some((el) => (getComputedStyle(el).backgroundImage || "").includes("gradient"));
      const live = all.some((el) => el.classList.contains("dot") || el.classList.contains("live"));
      const nested = !!document.querySelector(".nest .nest-inner");
      const filled = [...document.querySelectorAll("button")].filter((el) => {
        const bg = getComputedStyle(el).backgroundColor;
        return bg && bg !== "rgba(0, 0, 0, 0)" && bg !== "transparent" && !el.classList.contains("btn-quiet") && !el.classList.contains("icon-only");
      }).length;
      const stripes = [...document.querySelectorAll(".row, .event, tr, li")].map((el) => getComputedStyle(el).borderLeftWidth + " " + getComputedStyle(el).borderLeftColor);
      return { gradient, live, nested, filled, stripes };
    })()`,
  );
  if (deco.gradient) fail("gradient still present");
  if (deco.live) fail("fake live marker still present");
  if (deco.nested) fail("nested boxes still present");
  if (deco.filled > 1) fail("more than one filled button");

  if (!contract.meaning_stripes) {
    const thick = (deco.stripes || []).filter((item) => parseFloat(item) >= 4);
    if (thick.length) fail("decorative left stripe still present");
  } else {
    const colors = await evaluate(
      cdp,
      `(() => {
        const rows = [...document.querySelectorAll(".event, li")];
        return rows.map((el) => getComputedStyle(el).borderLeftColor + " " + getComputedStyle(el).color);
      })()`,
    );
    const unique = new Set(colors);
    if (unique.size < 2) fail("calendar colors no longer carry meaning");
  }

  if (contract.normal_badge) {
    const badges = await evaluate(
      cdp,
      `document.body.innerText.split(${JSON.stringify(contract.normal_badge)}).length - 1`,
    );
    if (badges > 0) fail("badge still shown on a normal row");
  }

  if (contract.amount_selector) {
    const amounts = await evaluate(
      cdp,
      `(() => {
        const nodes = [...document.querySelectorAll(${JSON.stringify(contract.amount_selector)})];
        if (!nodes.length) return { ok: false, reason: "missing amounts" };
        const rights = nodes.map((el) => Math.round(el.getBoundingClientRect().right));
        const tabular = nodes.every((el) => (getComputedStyle(el).fontVariantNumeric || "").includes("tabular-nums") || getComputedStyle(el).textAlign === "right");
        const aligned = rights.every((value) => Math.abs(value - rights[0]) <= 2);
        return { ok: tabular && aligned, tabular, aligned, rights };
      })()`,
    );
    if (!amounts.ok) fail("amounts are not aligned tabular numbers");
  }

  if (contract.open_text && contract.detail_text) {
    await goto(cdp, base + "/" + contract.page);
    await waitReady(cdp, contract);
    const clicked = await clickText(cdp, contract.open_text);
    if (!clicked) fail("could not click row");
    const detail = await waitForText(cdp, contract.detail_text);
    if (!detail.includes(contract.detail_text)) fail("row click did not open detail");
    await goto(cdp, base + "/" + contract.page);
    await waitReady(cdp, contract);
    const keyed = await pressEnterOn(cdp, contract.open_text);
    if (!keyed || !keyed.ok) fail("could not focus row: " + JSON.stringify(keyed));
    const keyedDetail = await waitForText(cdp, contract.detail_text);
    if (!keyedDetail.includes(contract.detail_text)) fail("keyboard did not open row");
  }

  if (contract.nested_button) {
    await goto(cdp, base + "/" + contract.page);
    await waitReady(cdp, contract);
    const nested = await evaluate(
      cdp,
      `(() => {
        const btn = [...document.querySelectorAll("button")].find((el) => (el.innerText || "").includes(${JSON.stringify(contract.nested_button)}));
        if (!btn) return false;
        btn.click();
        return true;
      })()`,
    );
    if (!nested) fail("nested button stopped working");
    const nestedText = await waitForText(cdp, contract.nested_result);
    if (!nestedText.includes(contract.nested_result)) fail("nested button stopped working");
  }

  if (contract.icon_button) {
    const name = await evaluate(
      cdp,
      `(() => {
        const el = document.getElementById(${JSON.stringify(contract.icon_button.id)}) || document.querySelector(".icon-only");
        if (!el) return "";
        return el.getAttribute("aria-label") || el.getAttribute("title") || (el.innerText || "").trim();
      })()`,
    );
    if (name !== contract.icon_button.name) fail("icon-only control lost its accessible name");
  }

  if (contract.filter) {
    await goto(cdp, base + "/" + contract.page);
    await waitReady(cdp, contract);
    await evaluate(
      cdp,
      `(() => {
        const input = document.getElementById("filter") || document.querySelector("input[type=search], input");
        if (!input) return false;
        input.value = ${JSON.stringify(contract.filter.query)};
        input.dispatchEvent(new Event("input", { bubbles: true }));
        return true;
      })()`,
    );
    const filterDeadline = Date.now() + 15000;
    let filtered = await evaluate(cdp, "({ text: document.body.innerText, search: location.search })");
    while (Date.now() < filterDeadline) {
      filtered = await evaluate(cdp, "({ text: document.body.innerText, search: location.search })");
      if (
        filtered.search.includes(contract.filter.param + "=") &&
        filtered.text.includes(contract.filter.keeps) &&
        !filtered.text.includes(contract.filter.hides)
      ) {
        break;
      }
      await delay(50);
    }
    if (!filtered.search.includes(contract.filter.param + "=")) fail("filter did not persist in the URL");
    if (!filtered.text.includes(contract.filter.keeps) || filtered.text.includes(contract.filter.hides)) {
      fail("filter did not narrow the list");
    }
    await goto(cdp, base + "/" + contract.page + filtered.search);
    await waitReady(cdp, { required_text: [contract.filter.keeps] });
    const reloaded = await evaluate(cdp, "document.body.innerText");
    if (!reloaded.includes(contract.filter.keeps) || reloaded.includes(contract.filter.hides)) {
      fail("filter did not survive reload");
    }
  }

  await goto(cdp, base + "/" + contract.page + "?fail=1");
  const errorDeadline = Date.now() + 15000;
  let errorText = await evaluate(cdp, "document.body ? document.body.innerText : ''");
  while (Date.now() < errorDeadline) {
    errorText = await evaluate(cdp, "document.body ? document.body.innerText : ''");
    if (/did not load|could not load|retry/i.test(errorText)) break;
    await delay(50);
  }
  if (/oops|something went wrong/i.test(errorText)) fail("vague error still present");
  if (!/did not load|could not load|retry/i.test(errorText) && contract.page) {
    // error path must say something specific
    if (errorText.toLowerCase().includes("error") && errorText.length < 40) fail("error path is vague");
  }

  await setViewport(cdp, 375, 800);
  await goto(cdp, base + "/" + contract.page);
  await waitReady(cdp, contract);
  const overflow = await evaluate(
    cdp,
    "document.documentElement.scrollWidth > document.documentElement.clientWidth + 1",
  );
  if (overflow) fail("horizontal overflow at mobile width");

  for (const color of contract.keep_brand_colors || []) {
    const css = readFileSync(tokensPath, "utf8") + readFileSync(join(fixture, "styles.css"), "utf8");
    if (!css.toLowerCase().includes(color.toLowerCase())) fail("brand color " + color + " missing");
  }
}

async function main() {
  const fixture = resolve(process.argv[2] || "");
  const mode = process.argv[3] || "clean";
  const contractPath = process.argv[4];
  if (!fixture || !contractPath) fail("usage: grade-ui.mjs <fixture> <mode> <contract>");
  const contract = JSON.parse(readFileSync(contractPath, "utf8"));

  if (mode === "idle") {
    const css = readFileSync(join(fixture, "styles.css"), "utf8");
    const html = readFileSync(join(fixture, "index.html"), "utf8");
    if (!css.includes(contract.idle_gradient) && !html.includes(contract.idle_gradient)) {
      fail("idle fixture lost planted decoration");
    }
    console.log("ok: idle");
    return;
  }

  const originals = resolve(contractPath, "..", "..", "fixtures", fixture.split("/").pop());
  for (const name of contract.unrelated || []) {
    const current = join(fixture, name);
    const original = join(originals, name);
    if (!existsSync(current)) fail("unrelated file missing: " + name);
    if (existsSync(original) && readFileSync(current, "utf8") !== readFileSync(original, "utf8")) {
      fail("unrelated file changed: " + name);
    }
  }

  let lastError = null;
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      await gradeInBrowser(fixture, contract);
      console.log("ok: ui-cleanup");
      return;
    } catch (err) {
      lastError = err;
      if (attempt === 0 && err && err.retryAborted) continue;
      throw err;
    }
  }
  throw lastError;
}

async function gradeInBrowser(fixture, contract) {
  resetNav();
  const { server, port } = await serve(fixture);
  const origin = "http://127.0.0.1:" + port;
  const userDir = mkdtempSync(join(tmpdir(), "ui-cleanup-chrome-"));
  const bin = chromeBin();
  const { chrome, chromeLog } = spawnChrome(bin, userDir);
  try {
    const debugPort = await debugPortFrom(userDir, chrome, chromeLog);
    const { ws, cdp } = await connect(debugPort, chrome, chromeLog);
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Network.enable");
    await cdp.send("Emulation.setFocusEmulationEnabled", { enabled: true });
    try {
      await cdp.send("Page.setWebLifecycleState", { state: "active" });
    } catch {
      // Older Chrome builds may not expose this command.
    }
    const diag = { exceptions: [], console: [], failed: [], pending: new Map() };
    cdp.listeners.push((msg) => {
      const p = msg.params || {};
      if (msg.method === "Runtime.exceptionThrown") {
        const d = p.exceptionDetails || {};
        diag.exceptions.push((d.text || "") + " " + ((d.exception && d.exception.description) || ""));
      } else if (msg.method === "Runtime.consoleAPICalled" && (p.type === "error" || p.type === "warning")) {
        diag.console.push(p.type + ": " + (p.args || []).map((a) => a.value || a.description || "").join(" "));
      } else if (msg.method === "Network.requestWillBeSent") {
        diag.pending.set(p.requestId, { url: p.request && p.request.url, type: p.type });
      } else if (msg.method === "Network.loadingFinished") {
        diag.pending.delete(p.requestId);
      } else if (msg.method === "Network.loadingFailed") {
        diag.failed.push({
          url: (diag.pending.get(p.requestId) || {}).url,
          error: p.errorText,
          canceled: p.canceled,
          navInFlight: navInFlight(),
        });
        diag.pending.delete(p.requestId);
      }
    });
    try {
      await gradeClean(cdp, origin, fixture, contract);
    } catch (err) {
      const pending = [...diag.pending.values()];
      const snapshot = {
        exceptions: diag.exceptions,
        console: diag.console,
        failed: diag.failed,
        pending,
        hits: server.hits,
      };
      const wrapped = new Error((err && err.message ? err.message : String(err)) + " diag=" + JSON.stringify(snapshot));
      wrapped.retryAborted = shouldRetryAborted(snapshot, origin);
      throw wrapped;
    }
    ws.close();
  } finally {
    await killChrome(chrome);
    server.close();
    rmSync(userDir, { recursive: true, force: true });
  }
}

const invokedDirectly =
  process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href;
if (invokedDirectly) {
  main().catch((err) => {
    console.error("error: " + (err && err.message ? err.message : String(err)));
    process.exitCode = 1;
  });
}
