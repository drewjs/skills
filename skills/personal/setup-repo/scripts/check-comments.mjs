#!/usr/bin/env node
import { createRequire } from "node:module";
import { spawnSync } from "node:child_process";
import {
  existsSync,
  readdirSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { dirname, extname, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const SCRIPT_DIR = dirname(fileURLToPath(import.meta.url));
const JS_EXT = new Set([".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"]);
const CSS_EXT = new Set([".css", ".scss"]);
const PY_EXT = new Set([".py"]);
const SH_EXT = new Set([".sh"]);

function fail(message) {
  process.stderr.write("error: " + message + "\n");
  process.exit(1);
}

function loadTypescript(root) {
  const tries = [
    () => createRequire(join(root, "package.json"))("typescript"),
    () => createRequire(join(SCRIPT_DIR, "package.json"))("typescript"),
    () => createRequire(join(process.cwd(), "package.json"))("typescript"),
  ];
  for (const load of tries) {
    try {
      return load();
    } catch {
    }
  }
  fail("typescript is required to scan JS and TS files");
}

function parseArgs(argv) {
  const opts = {
    root: process.cwd(),
    config: null,
    baseline: null,
    updateBaseline: false,
    initBaseline: false,
    force: false,
    ratchetAgainst: null,
  };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === "--update-baseline") opts.updateBaseline = true;
    else if (arg === "--init-baseline") opts.initBaseline = true;
    else if (arg === "--force") opts.force = true;
    else if (arg === "--ratchet-against") opts.ratchetAgainst = argv[++i];
    else if (arg === "--config") opts.config = argv[++i];
    else if (arg === "--baseline") opts.baseline = argv[++i];
    else if (arg === "--root") opts.root = argv[++i];
    else if (arg === "--help" || arg === "-h") {
      process.stdout.write(
        "usage: check-comments.mjs [--root dir] [--config file] [--baseline file] [--update-baseline] [--init-baseline] [--force] [--ratchet-against git-ref]\n" +
          "--ratchet-against git-ref  fail if findings grew relative to comments-baseline.json at git-ref\n" +
          "--init-baseline  write the current findings as the baseline when none exists, or when the baseline is empty; --force overwrites a non-empty baseline\n" +
          "--update-baseline  drop stale baseline entries and lower occurrence counts; never add findings\n",
      );
      process.exit(0);
    } else fail("unknown argument: " + arg);
  }
  if (opts.ratchetAgainst === undefined) fail("--ratchet-against needs a git-ref");
  opts.root = resolve(opts.root);
  opts.config = resolve(opts.root, opts.config || "comments.json");
  opts.baseline = resolve(opts.root, opts.baseline || "comments-baseline.json");
  return opts;
}

function readJson(path, fallback) {
  if (!existsSync(path)) return fallback;
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch (err) {
    fail(path + " is not valid JSON: " + err.message);
  }
}

function parseConfig(raw, path) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    fail(path + " must be a JSON object");
  }
  const globs = raw.globs;
  if (!Array.isArray(globs) || globs.some((g) => typeof g !== "string")) {
    fail(path + " needs a globs array of strings");
  }
  const lintRuleAllowlist = raw.lintRuleAllowlist ?? [];
  const testPathGlobs = raw.testPathGlobs ?? [];
  const ignore = raw.ignore ?? [];
  if (!Array.isArray(lintRuleAllowlist) || lintRuleAllowlist.some((g) => typeof g !== "string")) {
    fail(path + " lintRuleAllowlist must be an array of strings");
  }
  if (!Array.isArray(testPathGlobs) || testPathGlobs.some((g) => typeof g !== "string")) {
    fail(path + " testPathGlobs must be an array of strings");
  }
  if (!Array.isArray(ignore) || ignore.some((g) => typeof g !== "string")) {
    fail(path + " ignore must be an array of strings");
  }
  return {
    globs,
    ignore,
    lintRuleAllowlist,
    testPathGlobs,
    allowTsExpectErrorInTests: raw.allowTsExpectErrorInTests === true,
  };
}

function parseBaseline(raw, path) {
  if (raw == null) return [];
  const entries = Array.isArray(raw) ? raw : raw.entries;
  if (!Array.isArray(entries)) fail(path + " needs an entries array");
  return entries.map((entry, index) => {
    if (!entry || typeof entry.file !== "string" || typeof entry.text !== "string") {
      fail(path + " entry " + index + " needs file and text");
    }
    const count = entry.count == null ? 1 : entry.count;
    if (!Number.isInteger(count) || count < 1) {
      fail(path + " entry " + index + " count must be a positive integer");
    }
    return { file: entry.file, text: entry.text, count };
  });
}

function globToRegExp(glob) {
  let i = 0;
  let out = "^";
  while (i < glob.length) {
    const c = glob[i];
    if (c === "*" && glob[i + 1] === "*") {
      if (glob[i + 2] === "/") {
        out += "(?:.*/)?";
        i += 3;
      } else {
        out += ".*";
        i += 2;
      }
    } else if (c === "*") {
      out += "[^/]*";
      i += 1;
    } else if (c === "?") {
      out += "[^/]";
      i += 1;
    } else if (c === "{") {
      const end = glob.indexOf("}", i);
      if (end === -1) {
        out += "\\{";
        i += 1;
      } else {
        const parts = glob.slice(i + 1, end).split(",").map((p) => p.replace(/[.+^${}()|[\]\\]/g, "\\$&"));
        out += "(?:" + parts.join("|") + ")";
        i = end + 1;
      }
    } else if ("+.^$()|[]\\".includes(c)) {
      out += "\\" + c;
      i += 1;
    } else {
      out += c;
      i += 1;
    }
  }
  out += "$";
  return new RegExp(out);
}

function matchAny(rel, globs) {
  const posix = rel.split(sep).join("/");
  return globs.some((g) => globToRegExp(g).test(posix));
}

function walk(root, ignore) {
  const files = [];
  const stack = [root];
  while (stack.length) {
    const dir = stack.pop();
    let entries;
    try {
      entries = readdirSync(dir, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of entries) {
      const path = join(dir, entry.name);
      const rel = relative(root, path).split(sep).join("/");
      if (matchAny(rel, ignore) || matchAny(rel + "/", ignore)) continue;
      if (entry.isDirectory()) stack.push(path);
      else if (entry.isFile()) files.push(rel);
    }
  }
  files.sort();
  return files;
}

function lineStarts(src) {
  const starts = [0];
  for (let i = 0; i < src.length; i++) {
    if (src[i] === "\n") starts.push(i + 1);
  }
  return starts;
}

function lineOf(starts, pos) {
  let lo = 0;
  let hi = starts.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (starts[mid] <= pos) lo = mid;
    else hi = mid - 1;
  }
  return lo + 1;
}

function normalizeText(raw) {
  let text = raw.trim();
  if (text.startsWith("#!")) return text;
  if (text.startsWith("///")) text = text.slice(3);
  else if (text.startsWith("//")) text = text.slice(2);
  else if (text.startsWith("/*") && text.endsWith("*/")) text = text.slice(2, -2);
  else if (text.startsWith("#")) text = text.slice(1);
  return text.replace(/\s+/g, " ").trim();
}

function scriptKind(ts, file) {
  const ext = extname(file);
  if (ext === ".tsx") return ts.ScriptKind.TSX;
  if (ext === ".jsx") return ts.ScriptKind.JSX;
  if (ext === ".ts") return ts.ScriptKind.TS;
  return ts.ScriptKind.JS;
}

function isCommentKind(ts, kind) {
  return (
    kind === ts.SyntaxKind.JSDocComment ||
    kind === ts.SyntaxKind.SingleLineCommentTrivia ||
    kind === ts.SyntaxKind.MultiLineCommentTrivia
  );
}

function scanJs(ts, src, file) {
  const sf = ts.createSourceFile(file, src, ts.ScriptTarget.Latest, true, scriptKind(ts, file));
  const tokens = [];
  const comments = [];
  const seen = new Set();
  const pushComment = (pos, end, kind) => {
    const key = pos + ":" + end;
    if (seen.has(key)) return;
    seen.add(key);
    comments.push({
      kind,
      raw: src.slice(pos, end),
      line: sf.getLineAndCharacterOfPosition(pos).line + 1,
      pos,
    });
  };
  const walk = (node) => {
    if (isCommentKind(ts, node.kind)) {
      pushComment(
        node.pos,
        node.end,
        node.kind === ts.SyntaxKind.SingleLineCommentTrivia ? "line" : "block",
      );
      return;
    }
    const children = node.getChildren(sf);
    if (!children.length) tokens.push(node);
    else children.forEach(walk);
  };
  walk(sf);
  const shielded = [];
  const shieldKinds = new Set([
    ts.SyntaxKind.StringLiteral,
    ts.SyntaxKind.NoSubstitutionTemplateLiteral,
    ts.SyntaxKind.TemplateHead,
    ts.SyntaxKind.TemplateMiddle,
    ts.SyntaxKind.TemplateTail,
    ts.SyntaxKind.RegularExpressionLiteral,
    ts.SyntaxKind.JsxText,
    ts.SyntaxKind.JsxTextAllWhiteSpaces,
  ]);
  for (const token of tokens) {
    if (!shieldKinds.has(token.kind)) continue;
    shielded.push({ start: token.getStart(sf), end: token.getEnd() });
  }
  shielded.sort((a, b) => a.start - b.start);
  const overlapsShield = (pos, end) => {
    let lo = 0;
    let hi = shielded.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (shielded[mid].end <= pos) lo = mid + 1;
      else hi = mid;
    }
    for (let i = lo; i < shielded.length && shielded[i].start < end; i++) {
      if (pos < shielded[i].end && end > shielded[i].start) return true;
    }
    return false;
  };
  const add = (ranges) => {
    if (!ranges) return;
    for (const range of ranges) {
      if (overlapsShield(range.pos, range.end)) continue;
      pushComment(
        range.pos,
        range.end,
        range.kind === ts.SyntaxKind.MultiLineCommentTrivia ? "block" : "line",
      );
    }
  };
  add(ts.getLeadingCommentRanges(src, 0));
  for (const token of tokens) {
    add(ts.getLeadingCommentRanges(src, token.pos));
    add(ts.getTrailingCommentRanges(src, token.end));
    add(ts.getLeadingCommentRanges(src, token.getFullStart()));
    add(ts.getTrailingCommentRanges(src, token.getEnd()));
  }
  add(ts.getLeadingCommentRanges(src, src.length));
  comments.sort((a, b) => a.pos - b.pos);
  if (src.startsWith("#!")) {
    const end = src.indexOf("\n");
    comments.unshift({
      kind: "shebang",
      raw: end === -1 ? src : src.slice(0, end),
      line: 1,
      pos: 0,
    });
  }
  return comments;
}

function scanCss(src) {
  const comments = [];
  const starts = lineStarts(src);
  let i = 0;
  const n = src.length;
  const skipString = (q) => {
    i += 1;
    while (i < n && src[i] !== q) {
      if (src[i] === "\\") i += 2;
      else i += 1;
    }
    i += 1;
  };
  while (i < n) {
    const c = src[i];
    if (c === '"' || c === "'") {
      skipString(c);
      continue;
    }
    if (
      (c === "u" || c === "U") &&
      src.slice(i, i + 4).toLowerCase() === "url("
    ) {
      i += 4;
      while (i < n && (src[i] === " " || src[i] === "\t" || src[i] === "\n" || src[i] === "\r")) i += 1;
      if (src[i] === '"' || src[i] === "'") {
        skipString(src[i]);
      } else {
        while (i < n && src[i] !== ")") {
          if (src[i] === "\\") i += 2;
          else i += 1;
        }
      }
      if (src[i] === ")") i += 1;
      continue;
    }
    if (c === "/" && src[i + 1] === "*") {
      const start = i;
      i += 2;
      while (i < n && !(src[i] === "*" && src[i + 1] === "/")) i += 1;
      i = Math.min(n, i + 2);
      comments.push({
        kind: "block",
        raw: src.slice(start, i),
        line: lineOf(starts, start),
        pos: start,
      });
      continue;
    }
    if (c === "/" && src[i + 1] === "/") {
      const start = i;
      i += 2;
      while (i < n && src[i] !== "\n") i += 1;
      comments.push({
        kind: "line",
        raw: src.slice(start, i),
        line: lineOf(starts, start),
        pos: start,
      });
      continue;
    }
    i += 1;
  }
  return comments;
}

function scanPython(src, file) {
  const proc = spawnSync(
    "python3",
    [
      "-c",
      "import io,json,sys,tokenize\nsrc=sys.stdin.read()\nout=[]\nfor tok in tokenize.generate_tokens(io.StringIO(src).readline):\n    if tok.type==tokenize.COMMENT:\n        out.append({'line': tok.start[0], 'raw': tok.string})\nprint(json.dumps(out))",
    ],
    { input: src, encoding: "utf8" },
  );
  if (proc.status !== 0) {
    fail("python tokenize failed for " + file + ": " + (proc.stderr || proc.stdout));
  }
  return JSON.parse(proc.stdout).map((item) => ({
    kind: item.raw.startsWith("#!") ? "shebang" : "line",
    raw: item.raw,
    line: item.line,
    pos: 0,
  }));
}

function scanShell(src) {
  const comments = [];
  let i = 0;
  const n = src.length;
  let line = 1;
  const heredocs = [];
  const peek = (k = 0) => (i + k < n ? src[i + k] : "");
  while (i < n) {
    if (heredocs.length && (i === 0 || src[i - 1] === "\n")) {
      const [delim, stripTabs] = heredocs[0];
      let j = i;
      while (j < n && src[j] !== "\n") j += 1;
      const raw = src.slice(i, j);
      const cmp = stripTabs ? raw.replace(/^\t+/, "") : raw;
      if (cmp === delim) heredocs.shift();
      i = j < n ? j + 1 : j;
      line += 1;
      continue;
    }
    const c = src[i];
    if (c === "\n") {
      line += 1;
      i += 1;
      continue;
    }
    if (c === " " || c === "\t" || c === "\r") {
      i += 1;
      continue;
    }
    if (c === "#" && (i === 0 || " \t\n\r;&|()<>".includes(src[i - 1]))) {
      if (i > 0 && (src[i - 1] === "$" || src[i - 1] === "{")) {
        i += 1;
        continue;
      }
      const start = i;
      while (i < n && src[i] !== "\n") i += 1;
      comments.push({
        kind: line === 1 && src.startsWith("#!") ? "shebang" : "line",
        raw: src.slice(start, i),
        line,
        pos: start,
      });
      continue;
    }
    if (c === "'") {
      i += 1;
      while (i < n && src[i] !== "'") {
        if (src[i] === "\n") line += 1;
        i += 1;
      }
      i += 1;
      continue;
    }
    if (c === '"') {
      i += 1;
      while (i < n && src[i] !== '"') {
        if (src[i] === "\\") {
          i += 2;
          continue;
        }
        if (src[i] === "\n") line += 1;
        i += 1;
      }
      i += 1;
      continue;
    }
    if (c === "`") {
      i += 1;
      while (i < n && src[i] !== "`") {
        if (src[i] === "\\") {
          i += 2;
          continue;
        }
        if (src[i] === "\n") line += 1;
        i += 1;
      }
      i += 1;
      continue;
    }
    if (c === "<" && peek(1) === "<") {
      i += 2;
      let strip = false;
      if (peek() === "-") {
        strip = true;
        i += 1;
      }
      while (peek() === " " || peek() === "\t") i += 1;
      let quote = null;
      if (peek() === "'" || peek() === '"') {
        quote = peek();
        i += 1;
      }
      const start = i;
      if (quote) {
        while (i < n && src[i] !== quote) i += 1;
        const delim = src.slice(start, i);
        i += 1;
        if (delim) heredocs.push([delim, strip]);
      } else {
        while (i < n && !" \t\n;&|()<>".includes(src[i])) i += 1;
        const delim = src.slice(start, i);
        if (delim) heredocs.push([delim, strip]);
      }
      continue;
    }
    i += 1;
  }
  return comments;
}

function isJsDoc(raw) {
  return raw.startsWith("/**") && !raw.startsWith("/**/");
}

function isLicenseHeader(text) {
  return (
    /^SPDX-License-Identifier:\s*\S+/i.test(text) ||
    /^Copyright\s+(?:\(c\)|©|\d{4})\b/i.test(text) ||
    /^Licensed under\b/i.test(text)
  );
}

function isReference(raw) {
  return /^\/\/\/\s*<reference\b/.test(raw.trim());
}

function headerLineOk(comment, src) {
  if (comment.line === 1) return true;
  return comment.line === 2 && src.startsWith("#!");
}

function isFormatIgnore(text) {
  return text === "prettier-ignore" || text === "oxfmt-ignore" || text.startsWith("prettier-ignore ") || text.startsWith("oxfmt-ignore ");
}

function parseOxlint(text) {
  const match = text.match(/^oxlint-disable(?:-next-line)?\s+(\S+)(?:\s+--\s+(.+))?$/);
  if (!match) return null;
  return { rule: match[1], reason: (match[2] || "").trim() };
}

function parseExternal(text) {
  const match = text.match(/^EXTERNAL:\s+(.+?)\s+(https:\/\/\S+)$/);
  if (!match) return null;
  return { why: match[1].trim(), link: match[2] };
}

function allowed(comment, file, config, src) {
  const raw = comment.raw.trim();
  const text = normalizeText(raw);
  if (comment.kind === "shebang" && comment.line === 1) return { ok: true };
  if (comment.line === 1 && raw.startsWith("#!")) return { ok: true };
  if (isJsDoc(raw)) return { ok: false, reason: "JSDoc is banned" };
  if (isLicenseHeader(text)) {
    if (headerLineOk(comment, src)) return { ok: true };
    return { ok: false, reason: "license header is allowed only on line 1" };
  }
  if (isReference(raw)) {
    if (headerLineOk(comment, src)) return { ok: true };
    return { ok: false, reason: "/// <reference is allowed only on line 1" };
  }
  if (isFormatIgnore(text)) return { ok: true };
  if (text === "@ts-ignore" || text.startsWith("@ts-ignore ") || text === "@ts-nocheck" || text.startsWith("@ts-nocheck ")) {
    return { ok: false, reason: "@ts-ignore and @ts-nocheck are banned" };
  }
  if (text === "@ts-expect-error" || text.startsWith("@ts-expect-error ") || text.startsWith("@ts-expect-error:")) {
    const reason = text.replace(/^@ts-expect-error:?\s*/, "").trim();
    if (!reason) return { ok: false, reason: "@ts-expect-error needs a reason" };
    if (!config.allowTsExpectErrorInTests) {
      return { ok: false, reason: "@ts-expect-error is banned unless the repo opts in" };
    }
    if (!matchAny(file, config.testPathGlobs)) {
      return { ok: false, reason: "@ts-expect-error is allowed only under test paths" };
    }
    return { ok: true };
  }
  const ox = parseOxlint(text);
  if (ox) {
    if (!ox.reason) return { ok: false, reason: "oxlint-disable needs a reason after --" };
    if (!config.lintRuleAllowlist.includes(ox.rule)) {
      return { ok: false, reason: "oxlint rule " + ox.rule + " is not on the allowlist" };
    }
    return { ok: true };
  }
  if (text.startsWith("oxlint-disable")) {
    return { ok: false, reason: "oxlint-disable needs <rule> -- <reason>" };
  }
  const ext = parseExternal(text);
  if (ext) return { ok: true };
  if (text.startsWith("EXTERNAL:")) {
    return { ok: false, reason: "EXTERNAL needs a reason and an https link" };
  }
  return { ok: false, reason: "comment is not on the allowlist" };
}

function extract(ts, root, rel) {
  const path = join(root, rel);
  const src = readFileSync(path, "utf8");
  const ext = extname(rel);
  if (JS_EXT.has(ext)) return { src, comments: scanJs(ts, src, rel) };
  if (CSS_EXT.has(ext)) return { src, comments: scanCss(src) };
  if (PY_EXT.has(ext)) return { src, comments: scanPython(src, rel) };
  if (SH_EXT.has(ext)) return { src, comments: scanShell(src) };
  return { src, comments: [] };
}

function findingKey(file, text) {
  return file + "\0" + text;
}

function countMap(entries) {
  const counts = new Map();
  for (const entry of entries) {
    const key = findingKey(entry.file, entry.text);
    counts.set(key, (counts.get(key) || 0) + (entry.count || 1));
  }
  return counts;
}

function findingsFromCounts(findings) {
  const map = new Map();
  for (const item of findings) {
    const key = findingKey(item.file, item.text);
    const prev = map.get(key);
    if (prev) prev.count += 1;
    else map.set(key, { file: item.file, text: item.text, count: 1, line: item.line, reason: item.reason, raw: item.raw });
  }
  return map;
}

function baselineEntries(map) {
  return [...map.values()]
    .map((item) => ({ file: item.file, text: item.text, count: item.count }))
    .sort((a, b) => (a.file + "\0" + a.text).localeCompare(b.file + "\0" + b.text));
}

function loadRefBaseline(root, ref, baselinePath) {
  const parsed = spawnSync("git", ["-C", root, "rev-parse", "--verify", ref + "^{commit}"], {
    encoding: "utf8",
  });
  if (parsed.status !== 0) {
    fail("cannot read git ref " + ref + (parsed.stderr ? ": " + parsed.stderr.trim() : ""));
  }
  const rel = relative(root, baselinePath).split(sep).join("/");
  const proc = spawnSync("git", ["-C", root, "show", ref + ":" + rel], {
    encoding: "utf8",
  });
  if (proc.status !== 0) {
    fail("cannot read " + rel + " at " + ref + (proc.stderr ? ": " + proc.stderr.trim() : ""));
  }
  try {
    return parseBaseline(JSON.parse(proc.stdout), ref + ":" + rel);
  } catch (err) {
    fail(ref + ":" + rel + " is not valid JSON: " + err.message);
  }
}

function collectFindings(ts, root, files, config) {
  const findings = [];
  for (const rel of files) {
    const extracted = extract(ts, root, rel);
    for (const comment of extracted.comments) {
      if (comment.kind === "shebang" || (comment.line === 1 && comment.raw.startsWith("#!"))) {
        continue;
      }
      const verdict = allowed(comment, rel, config, extracted.src);
      if (!verdict.ok) {
        findings.push({
          file: rel,
          text: normalizeText(comment.raw),
          line: comment.line,
          reason: verdict.reason,
          raw: comment.raw.trim(),
        });
      }
    }
  }
  return findings;
}

function baselineIsEmpty(path) {
  if (!existsSync(path)) return true;
  const entries = parseBaseline(readJson(path, { entries: [] }), path);
  return countMap(entries).size === 0;
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (!existsSync(opts.config)) fail("missing config " + opts.config);
  const config = parseConfig(readJson(opts.config), opts.config);
  const files = walk(opts.root, config.ignore).filter((rel) => matchAny(rel, config.globs));
  const needsTs = files.some((rel) => JS_EXT.has(extname(rel)));
  const ts = needsTs ? loadTypescript(opts.root) : null;
  const findings = collectFindings(ts, opts.root, files, config);
  const current = findingsFromCounts(findings);
  if (opts.initBaseline) {
    if (!opts.force && existsSync(opts.baseline) && !baselineIsEmpty(opts.baseline)) {
      fail("--init-baseline refuses to overwrite a non-empty baseline without --force");
    }
    const entries = baselineEntries(current);
    writeFileSync(opts.baseline, JSON.stringify({ entries }, null, 2) + "\n");
    process.stdout.write("ok: baseline initialized with " + entries.length + " entries\n");
    return;
  }
  const baseline = parseBaseline(readJson(opts.baseline, { entries: [] }), opts.baseline);
  const baselineCounts = countMap(baseline);
  if (opts.ratchetAgainst) {
    const refBaseline = loadRefBaseline(opts.root, opts.ratchetAgainst, opts.baseline);
    const refCounts = countMap(refBaseline);
    const grown = [];
    for (const item of current.values()) {
      const key = findingKey(item.file, item.text);
      if (item.count > (refCounts.get(key) || 0)) grown.push(item);
    }
    for (const item of grown) {
      process.stdout.write(
        "grew: " + item.file + ":" + item.line + ": " + item.reason + ": " + item.raw + "\n",
      );
    }
    if (grown.length) {
      process.stderr.write("error: findings grew relative to " + opts.ratchetAgainst + "\n");
      process.exit(1);
    }
    process.stdout.write("ok: comments ratchet\n");
    return;
  }
  if (opts.updateBaseline) {
    const next = [];
    for (const [key, count] of baselineCounts) {
      const currentCount = current.get(key)?.count || 0;
      if (currentCount <= 0) continue;
      const [file, text] = key.split("\0");
      next.push({ file, text, count: Math.min(count, currentCount) });
    }
    next.sort((a, b) => (a.file + "\0" + a.text).localeCompare(b.file + "\0" + b.text));
    writeFileSync(opts.baseline, JSON.stringify({ entries: next }, null, 2) + "\n");
    process.stdout.write("ok: baseline shrunk to " + next.length + " entries\n");
    return;
  }
  const added = [];
  const stale = [];
  for (const item of current.values()) {
    const key = findingKey(item.file, item.text);
    if (item.count > (baselineCounts.get(key) || 0)) added.push(item);
  }
  for (const [key, count] of baselineCounts) {
    const currentCount = current.get(key)?.count || 0;
    if (count > currentCount) {
      const [file, text] = key.split("\0");
      stale.push({ file, text });
    }
  }
  for (const item of added) {
    process.stdout.write(
      "new: " + item.file + ":" + item.line + ": " + item.reason + ": " + item.raw + "\n",
    );
  }
  for (const item of stale) {
    process.stdout.write("stale: " + item.file + ": " + item.text + "\n");
  }
  if (added.length || stale.length) {
    process.stderr.write(
      "error: " + added.length + " new comment(s), " + stale.length + " stale baseline entr" + (stale.length === 1 ? "y" : "ies") + "\n",
    );
    process.exit(1);
  }
  process.stdout.write("ok: comments\n");
}

main();
