#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "skills" / "personal" / "setup-repo" / "scripts" / "check-comments.mjs"
INSTALL = ROOT / "skills" / "personal" / "setup-repo" / "scripts" / "install-comments.sh"
DEFAULT_CONFIG = ROOT / "skills" / "personal" / "setup-repo" / "scripts" / "comments.default.json"


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def run(cmd, cwd, env=None):
    merged = os.environ.copy()
    if env:
        merged.update(env)
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=merged,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def snapshot(root):
    rows = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            rows.append(rel + "\0" + path.read_text(encoding="utf-8"))
    return "\n".join(rows)


def make_repo(base):
    write(base / "package.json", '{"name":"fixture","devDependencies":{"typescript":"5.9.3"}}\n')
    shutil.copy(DEFAULT_CONFIG, base / "comments.json")
    write(base / "comments-baseline.json", '{"entries":[]}\n')
    node_modules = ROOT / "node_modules"
    if node_modules.is_dir():
        os.symlink(node_modules, base / "node_modules")
    return base


def check(repo):
    return run(["node", str(CHECKER), "--root", str(repo)], cwd=str(repo))


BANNED = ("// @ts-ignore", "/** doc */", "// plain note")
NESTED = (
    "\nconst __sweepValue = 1;\n"
    "const __sweepText = `outer ${\n"
    "  `inner ${\n"
    "    __sweepValue%s\n"
    "  }`\n"
    "}`;\n"
)


def repo_js_files():
    files = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [name for name in dirnames if name not in {".git", "node_modules", ".scratch"}]
        for name in filenames:
            if name.endswith((".ts", ".tsx", ".js")):
                files.append(Path(dirpath) / name)
    vendored = ROOT / "evals" / "setup-repo" / "fixtures" / "comment-sweep"
    for path in sorted(vendored.glob("*")):
        if path.suffix in {".ts", ".tsx", ".js"}:
            files.append(path)
    unique = []
    seen = set()
    for path in files:
        key = path.resolve()
        if key in seen:
            continue
        seen.add(key)
        unique.append(path)
    return unique


def sweep(base):
    misses = 0
    files = repo_js_files()
    if not files:
        fail("sweep found no .ts/.tsx/.js files")
    for index, source in enumerate(files):
        original = source.read_text(encoding="utf-8")
        for banned in BANNED:
            for place, body in (
                ("end", original + "\n" + banned + "\n"),
                ("nested", original + NESTED % (" " + banned)),
            ):
                repo = make_repo(base / ("%s-%s-%s" % (index, banned.replace(" ", "_").replace("/", "_"), place)))
                suffix = source.suffix
                write(repo / "src" / ("sample" + suffix), body)
                status, out = check(repo)
                needle = banned[3:] if banned.startswith("// ") else banned
                if status == 0 or needle not in out:
                    misses += 1
                    print("miss: %s %s %s\n%s" % (source, banned, place, out), file=sys.stderr)
        repo = make_repo(base / ("%s-string" % index))
        write(
            repo / "src" / ("sample" + source.suffix),
            original + '\nconst __sweepSafe = "// not a comment";\n',
        )
        status, out = check(repo)
        if "// not a comment" in out and "new:" in out:
            misses += 1
            print("miss: string flagged in %s\n%s" % (source, out), file=sys.stderr)
    print("sweep misses: %s" % misses)
    return misses


def main():
    if not CHECKER.is_file():
        fail("missing checker")
    if not INSTALL.is_file():
        fail("missing installer")
    work = Path(tempfile.mkdtemp(prefix="setup-repo-comments."))
    try:
        allowed = make_repo(work / "allowed")
        write(
            allowed / "src" / "ok.ts",
            "#!/usr/bin/env node\n"
            "/// <reference types=\"node\" />\n"
            "const a = 1;\n"
            "// prettier-ignore\n"
            "const b = 2;\n"
            "// oxfmt-ignore\n"
            "const c = 3;\n"
            "// EXTERNAL: Node fetch needs this https://nodejs.org/api/globals.html\n"
            "const d = 4;\n",
        )
        write(
            allowed / "src" / "ok-license.ts",
            "// SPDX-License-Identifier: MIT\nconst licensed = true;\n",
        )
        cfg = json.loads((allowed / "comments.json").read_text(encoding="utf-8"))
        cfg["lintRuleAllowlist"] = ["no-unused-vars"]
        cfg["allowTsExpectErrorInTests"] = True
        write(allowed / "comments.json", json.dumps(cfg, indent=2) + "\n")
        write(
            allowed / "src" / "lint.ts",
            "// oxlint-disable-next-line no-unused-vars -- fixture keeps the unused binding\nconst unused = 1;\n",
        )
        write(
            allowed / "src" / "ok.test.ts",
            "// @ts-expect-error fixture proves the test opt-in\nconst n: number = 'x';\n",
        )
        write(allowed / "src" / "ok.css", "/* EXTERNAL: vendor prefix https://example.com/css */\n.a { color: red; }\n")
        write(
            allowed / "src" / "urls.css",
            ".a { background: url(https://cdn.example.com/a.png); }\n"
            ".b { background: url(//cdn.example.com/a.png); }\n"
            ".c { background: url(\"https://cdn.example.com/a.png\"); }\n",
        )
        write(
            allowed / "src" / "shebang-license.ts",
            "#!/usr/bin/env node\n// SPDX-License-Identifier: MIT\nconst licensed = true;\n",
        )
        status, out = check(allowed)
        if status != 0:
            fail("allowed forms should pass:\n%s" % out)

        header_fail = {
            "late-license.ts": "const n = 1;\n// SPDX-License-Identifier: MIT\n",
            "loose-license.ts": "// copyright later maybe\nconst n = 1;\n",
            "late-reference.ts": "const n = 1;\n/// <reference types=\"node\" />\n",
        }
        for name, text in header_fail.items():
            repo = make_repo(work / ("header-" + name.replace(".", "-")))
            write(repo / "src" / name, text)
            status, out = check(repo)
            if status == 0:
                fail("%s should fail:\n%s" % (name, out))

        jsdoc_type = make_repo(work / "jsdoc-type")
        write(
            jsdoc_type / "src" / "rollup.config.js",
            "/** @type {import('rollup').RollupOptions} */\nconst a = {};\n",
        )
        status, out = check(jsdoc_type)
        if status == 0 or "@type" not in out:
            fail("JSDoc @type import comment should be flagged:\n%s" % out)

        banned = make_repo(work / "banned")
        cases = {
            "jsdoc.ts": "/** public api */\nexport const n = 1;\n",
            "narration.ts": "const n = 1; // increment n\n",
            "ts-ignore.ts": "// @ts-ignore\nconst n = 1;\n",
            "ts-nocheck.ts": "// @ts-nocheck\nconst n = 1;\n",
            "expect-error.ts": "// @ts-expect-error not in tests\nconst n = 1;\n",
            "oxlint-reason.ts": "// oxlint-disable-next-line no-unused-vars\nconst n = 1;\n",
            "oxlint-rule.ts": "// oxlint-disable-next-line no-undef -- because\nconst n = 1;\n",
            "external-link.ts": "// EXTERNAL: missing link\nconst n = 1;\n",
            "block.ts": "/* leftover */\nconst n = 1;\n",
            "css-block.css": "/* leftover */\n.a { color: red; }\n",
        }
        for name, text in cases.items():
            repo = make_repo(work / ("ban-" + name.replace(".", "-")))
            folder = "src"
            write(repo / folder / name, text)
            status, out = check(repo)
            if status == 0:
                fail("%s should fail:\n%s" % (name, out))

        strings = make_repo(work / "strings")
        write(
            strings / "src" / "strings.ts",
            "const s = \"// not a comment\";\n"
            "const t = '/* nope */';\n"
            "const u = `template // still not ${s} /* no */`;\n"
            "const nested = `outer ${ `inner ${ `{${s}}` }` } // still not`;\n"
            "const braces = `a ${ {k: \"}\"} } ${ \"}\" }`;\n"
            "const r = /\\/\\/ not a comment/;\n"
            "const r2 = /[/*]/;\n",
        )
        write(
            strings / "src" / "view.tsx",
            "const x = <div>{\"// not a comment\"} // not a comment</div>;\n"
            "const y = <p>JSX text // not a comment</p>;\n",
        )
        write(
            strings / "src" / "urls.scss",
            ".hero { background: url(https://cdn.example.com/a.png); }\n"
            ".icon { background: url(//cdn.example.com/a.png); }\n",
        )
        write(strings / "src" / "strings.py", "s = '# not a comment'\n")
        write(strings / "src" / "strings.sh", "#!/usr/bin/env bash\necho \"# not a comment\"\ncat <<'EOF'\n# not a comment\nEOF\n")
        status, out = check(strings)
        if status != 0:
            fail("comment-like text inside strings and regex should pass:\n%s" % out)

        stale = make_repo(work / "stale")
        write(stale / "src" / "clean.ts", "const n = 1;\n")
        write(
            stale / "comments-baseline.json",
            json.dumps({"entries": [{"file": "src/clean.ts", "text": "gone"}]}, indent=2) + "\n",
        )
        status, out = check(stale)
        if status == 0:
            fail("stale baseline entry should fail:\n%s" % out)
        if "stale:" not in out:
            fail("stale baseline entry should say stale:\n%s" % out)

        fresh = make_repo(work / "fresh")
        write(fresh / "src" / "fresh.ts", "const n = 1; // brand new\n")
        status, out = check(fresh)
        if status == 0:
            fail("new comment should fail:\n%s" % out)
        if "new:" not in out:
            fail("new comment should say new:\n%s" % out)

        dup = make_repo(work / "dup")
        write(dup / "src" / "dup.ts", "const n = 1; // same\nconst m = 2; // same\n")
        write(
            dup / "comments-baseline.json",
            json.dumps({"entries": [{"file": "src/dup.ts", "text": "same", "count": 1}]}, indent=2) + "\n",
        )
        status, out = check(dup)
        if status == 0:
            fail("duplicate of a baselined comment should fail:\n%s" % out)
        write(
            dup / "comments-baseline.json",
            json.dumps({"entries": [{"file": "src/dup.ts", "text": "same", "count": 2}]}, indent=2) + "\n",
        )
        status, out = check(dup)
        if status != 0:
            fail("two identical comments matching count 2 should pass:\n%s" % out)
        write(dup / "src" / "dup.ts", "const n = 1; // same\n")
        status, out = check(dup)
        if status == 0 or "stale:" not in out:
            fail("removing one of two identical comments should be stale:\n%s" % out)
        status, out = run(
            ["node", str(CHECKER), "--root", str(dup), "--update-baseline"],
            cwd=str(dup),
        )
        if status != 0:
            fail("--update-baseline should shrink a duplicate count:\n%s" % out)
        after_dup = json.loads((dup / "comments-baseline.json").read_text(encoding="utf-8"))
        counts = [entry.get("count", 1) for entry in after_dup["entries"] if entry["text"] == "same"]
        if counts != [1]:
            fail("--update-baseline should reduce duplicate count from 2 to 1, got %s" % after_dup)
        status, out = check(dup)
        if status != 0:
            fail("baseline count 1 should match the remaining duplicate:\n%s" % out)

        init_repo = make_repo(work / "init")
        write(init_repo / "src" / "legacy.ts", "const n = 1; // legacy\n")
        os.remove(init_repo / "comments-baseline.json")
        status, out = run(
            ["node", str(CHECKER), "--root", str(init_repo), "--init-baseline"],
            cwd=str(init_repo),
        )
        if status != 0:
            fail("--init-baseline should write a missing baseline:\n%s" % out)
        status, out = check(init_repo)
        if status != 0:
            fail("initialized baseline should pass:\n%s" % out)
        status, out = run(
            ["node", str(CHECKER), "--root", str(init_repo), "--init-baseline"],
            cwd=str(init_repo),
        )
        if status == 0:
            fail("--init-baseline should refuse an existing baseline:\n%s" % out)
        empty_init = make_repo(work / "empty-init")
        write(empty_init / "src" / "legacy.ts", "const n = 1; // legacy\n")
        status, out = run(
            ["node", str(CHECKER), "--root", str(empty_init), "--init-baseline"],
            cwd=str(empty_init),
        )
        if status == 0:
            fail("--init-baseline should refuse an existing empty baseline:\n%s" % out)

        shrink = make_repo(work / "shrink")
        write(shrink / "src" / "shrink.ts", "const n = 1; // keep me\n")
        write(
            shrink / "comments-baseline.json",
            json.dumps(
                {
                    "entries": [
                        {"file": "src/shrink.ts", "text": "keep me"},
                        {"file": "src/shrink.ts", "text": "already gone"},
                    ]
                },
                indent=2,
            )
            + "\n",
        )
        status, out = run(
            ["node", str(CHECKER), "--root", str(shrink), "--update-baseline"],
            cwd=str(shrink),
        )
        if status != 0:
            fail("--update-baseline should succeed:\n%s" % out)
        after = json.loads((shrink / "comments-baseline.json").read_text(encoding="utf-8"))
        texts = [e["text"] for e in after["entries"]]
        if texts != ["keep me"]:
            fail("--update-baseline should only remove stale entries, got %s" % texts)
        write(shrink / "src" / "shrink.ts", "const n = 1; // keep me\nconst m = 2; // added\n")
        before = (shrink / "comments-baseline.json").read_text(encoding="utf-8")
        status, out = run(
            ["node", str(CHECKER), "--root", str(shrink), "--update-baseline"],
            cwd=str(shrink),
        )
        if status != 0:
            fail("--update-baseline must not add entries:\n%s" % out)
        after_text = (shrink / "comments-baseline.json").read_text(encoding="utf-8")
        if "added" in after_text:
            fail("--update-baseline added a new entry")
        if json.loads(after_text)["entries"] != json.loads(before)["entries"]:
            fail("--update-baseline changed matching entries")

        def parse_workflow(path):
            text = path.read_text(encoding="utf-8")
            lines = []
            for raw in text.splitlines():
                if not raw.strip() or raw.lstrip().startswith("#"):
                    continue
                lines.append((len(raw) - len(raw.lstrip(" ")), raw.strip()))

            def scalar(value):
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    return value[1:-1]
                return value

            def parse_block(index, indent):
                if index >= len(lines) or lines[index][0] < indent:
                    return None, index
                if lines[index][1].startswith("- "):
                    items = []
                    item_indent = lines[index][0]
                    while (
                        index < len(lines)
                        and lines[index][0] == item_indent
                        and lines[index][1].startswith("- ")
                    ):
                        rest = lines[index][1][2:]
                        index += 1
                        if ":" in rest:
                            key, value = rest.split(":", 1)
                            item = {key.strip(): scalar(value) if value.strip() else None}
                            if index < len(lines) and lines[index][0] > item_indent:
                                nested, index = parse_block(index, lines[index][0])
                                if isinstance(nested, dict):
                                    item.update(nested)
                            items.append(item)
                        else:
                            items.append(scalar(rest))
                    return items, index
                mapping = {}
                key_indent = lines[index][0]
                while (
                    index < len(lines)
                    and lines[index][0] == key_indent
                    and not lines[index][1].startswith("- ")
                ):
                    content = lines[index][1]
                    index += 1
                    if ":" not in content:
                        continue
                    key, value = content.split(":", 1)
                    key = key.strip().strip("\"'")
                    if value.strip():
                        mapping[key] = scalar(value)
                    elif index < len(lines) and (
                        lines[index][0] > key_indent
                        or (
                            lines[index][0] == key_indent
                            and lines[index][1].startswith("- ")
                        )
                    ):
                        nested, index = parse_block(index, lines[index][0])
                        mapping[key] = nested if nested is not None else {}
                    else:
                        mapping[key] = {}
                return mapping, index

            data, _ = parse_block(0, 0)
            if not isinstance(data, dict) or not data.get("jobs"):
                fail("%s did not parse as a workflow mapping" % path)
            return data

        def workflow_runs_checker(data):
            jobs = data.get("jobs") or {}
            for job in jobs.values():
                if not isinstance(job, dict):
                    continue
                for step in job.get("steps") or []:
                    if isinstance(step, dict) and "scripts/check-comments.mjs" in str(step.get("run", "")):
                        return True
            return False

        def on_pull_request(data):
            on = data.get("on", data.get(True))
            if on == "pull_request":
                return True
            if isinstance(on, list) and "pull_request" in on:
                return True
            return isinstance(on, dict) and "pull_request" in on

        install_repo = work / "install"
        write(install_repo / "package.json", '{"name":"install-me"}\n')
        write(
            install_repo / ".github" / "workflows" / "ci.yml",
            "name: ci\non:\n  push:\njobs:\n  check:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v5\n      - run: npm test\n",
        )
        status, out = run(["bash", str(INSTALL), str(install_repo)], cwd=str(ROOT))
        if status != 0:
            fail("first install failed:\n%s" % out)
        if not (install_repo / "scripts" / "check-comments.mjs").is_file():
            fail("install did not copy the checker")
        first = snapshot(install_repo)
        status, out = run(["bash", str(INSTALL), str(install_repo)], cwd=str(ROOT))
        if status != 0:
            fail("second install failed:\n%s" % out)
        second = snapshot(install_repo)
        if first != second:
            fail("second setup-repo install produced a diff")
        pkg = json.loads((install_repo / "package.json").read_text(encoding="utf-8"))
        if "scripts/check-comments.mjs" not in pkg.get("scripts", {}).get("check", ""):
            fail("install did not wire package.json scripts.check")
        push_ci = parse_workflow(install_repo / ".github" / "workflows" / "ci.yml")
        if workflow_runs_checker(push_ci):
            fail("install wired the checker into a push-only workflow")
        created = install_repo / ".github" / "workflows" / "check-comments.yml"
        if not created.is_file():
            fail("install did not create a pull_request workflow")
        created_data = parse_workflow(created)
        if not on_pull_request(created_data) or not workflow_runs_checker(created_data):
            fail("created workflow is not a pull_request checker job")

        indent_repo = work / "indent"
        write(indent_repo / "package.json", '{"name":"indent-me"}\n')
        write(
            indent_repo / ".github" / "workflows" / "ci.yml",
            "name: ci\n"
            "on:\n"
            "    pull_request:\n"
            "jobs:\n"
            "    check:\n"
            "        runs-on: ubuntu-latest\n"
            "        steps:\n"
            "        - uses: actions/checkout@v5\n"
            "        - run: npm test\n",
        )
        status, out = run(["bash", str(INSTALL), str(indent_repo)], cwd=str(ROOT))
        if status != 0:
            fail("indent install failed:\n%s" % out)
        indent_data = parse_workflow(indent_repo / ".github" / "workflows" / "ci.yml")
        if not workflow_runs_checker(indent_data):
            fail("install did not wire the 4-space pull_request workflow")
        indent_text = (indent_repo / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        if "        - run: node scripts/check-comments.mjs\n" not in indent_text:
            fail("install did not keep the workflow step indent:\n%s" % indent_text)

        reseed = work / "reseed"
        write(reseed / "package.json", '{"name":"reseed","devDependencies":{"typescript":"5.9.3"}}\n')
        os.symlink(ROOT / "node_modules", reseed / "node_modules")
        write(reseed / "src" / "ok.ts", "const n = 1;\n")
        status, out = run(["bash", str(INSTALL), str(reseed)], cwd=str(ROOT))
        if status != 0:
            fail("reseed install failed:\n%s" % out)
        write(reseed / "comments-baseline.json", '{"entries":[]}\n')
        write(reseed / "src" / "ok.ts", "const n = 1; // newly banned\n")
        before_baseline = (reseed / "comments-baseline.json").read_text(encoding="utf-8")
        status, out = run(["bash", str(INSTALL), str(reseed)], cwd=str(ROOT))
        if status != 0:
            fail("reinstall after a new comment failed:\n%s" % out)
        after_baseline = (reseed / "comments-baseline.json").read_text(encoding="utf-8")
        if after_baseline != before_baseline:
            fail("reinstall wrote findings into an existing empty baseline:\n%s" % after_baseline)
        status, out = run(
            ["node", str(reseed / "scripts" / "check-comments.mjs"), "--root", str(reseed)],
            cwd=str(reseed),
        )
        if status == 0:
            fail("reinstall must not absorb a newly banned comment into the baseline:\n%s" % out)

        no_ts = work / "no-ts"
        write(no_ts / "package.json", '{"name":"no-ts"}\n')
        write(no_ts / "src" / "ok.ts", "const n = 1;\n")
        before = snapshot(no_ts)
        status, out = run(["bash", str(INSTALL), str(no_ts)], cwd=str(ROOT))
        if status != 0:
            if snapshot(no_ts) != before:
                fail("install without typescript failed after writing files:\n%s" % out)
            fail("install without typescript should succeed and leave checking to the checker:\n%s" % out)
        status, out = run(
            ["node", str(no_ts / "scripts" / "check-comments.mjs"), "--root", str(no_ts)],
            cwd=str(no_ts),
            env={"NODE_PATH": ""},
        )
        if status == 0 or "install typescript" not in out:
            fail("checker should tell the user to install typescript:\n%s" % out)

        help_status, help_out = run(["node", str(CHECKER), "--help"], cwd=str(ROOT))
        if help_status != 0 or "--ratchet-against" not in help_out or "--init-baseline" not in help_out:
            fail("--help should document --ratchet-against and --init-baseline:\n%s" % help_out)

        ratchet = make_repo(work / "ratchet")
        write(ratchet / "src" / "ok.ts", "const n = 1; // keep me\nconst m = 2; // drop me\n")
        write(
            ratchet / "comments-baseline.json",
            json.dumps(
                {
                    "entries": [
                        {"file": "src/ok.ts", "text": "keep me"},
                        {"file": "src/ok.ts", "text": "drop me"},
                    ]
                },
                indent=2,
            )
            + "\n",
        )
        run(["git", "init"], cwd=str(ratchet))
        run(["git", "config", "user.email", "eval@example.com"], cwd=str(ratchet))
        run(["git", "config", "user.name", "eval"], cwd=str(ratchet))
        run(["git", "add", "comments.json", "comments-baseline.json", "src/ok.ts", "package.json"], cwd=str(ratchet))
        status, out = run(["git", "commit", "-m", "base"], cwd=str(ratchet))
        if status != 0:
            fail("ratchet fixture commit failed:\n%s" % out)
        write(ratchet / "src" / "ok.ts", "const n = 1; // keep me\nconst m = 2; // drop me\nconst x = 3; // grown\n")
        status, out = run(
            ["node", str(CHECKER), "--root", str(ratchet), "--ratchet-against", "HEAD"],
            cwd=str(ratchet),
        )
        if status == 0:
            fail("--ratchet-against should fail when findings grew:\n%s" % out)
        write(ratchet / "src" / "ok.ts", "const n = 1; // keep me\n")
        status, out = run(
            ["node", str(CHECKER), "--root", str(ratchet), "--ratchet-against", "HEAD"],
            cwd=str(ratchet),
        )
        if status != 0:
            fail("--ratchet-against should pass when findings shrank from a non-empty baseline:\n%s" % out)
        write(ratchet / "src" / "ok.ts", "const n = 1; // keep me\nconst m = 2; // keep me\n")
        status, out = run(
            ["node", str(CHECKER), "--root", str(ratchet), "--ratchet-against", "HEAD"],
            cwd=str(ratchet),
        )
        if status == 0:
            fail("--ratchet-against should fail when a duplicate occurrence grew:\n%s" % out)
        status, out = run(
            ["node", str(CHECKER), "--root", str(ratchet), "--ratchet-against", "no-such-ref"],
            cwd=str(ratchet),
        )
        if status == 0:
            fail("--ratchet-against unreadable ref should fail:\n%s" % out)

        perf = make_repo(work / "perf")
        for i in range(1000):
            write(perf / "src" / ("f%s.ts" % i), "export const n%s = %s;\n" % (i, i))
        started = time.perf_counter()
        status, out = check(perf)
        elapsed = time.perf_counter() - started
        print("perf 1000 ts files: %.3fs" % elapsed)
        if status != 0:
            fail("perf fixture should pass:\n%s" % out)
        if elapsed >= 3:
            fail("1000 TS files took %.3fs; target is under 3s" % elapsed)

        link_root = work / "link-root"
        write(link_root / "scripts" / "link-skills.sh", (ROOT / "scripts" / "link-skills.sh").read_text(encoding="utf-8"))
        os.chmod(link_root / "scripts" / "link-skills.sh", 0o755)
        write(link_root / "skills" / "experimental" / "demo" / "SKILL.md", "---\nname: demo\n---\n# demo\n")
        home = work / "link-home"
        dest = home / ".claude" / "skills"
        dest.mkdir(parents=True)
        victim = dest / "demo"
        victim.write_text("keep me\n", encoding="utf-8")
        agents = home / ".agents" / "skills"
        agents.mkdir(parents=True)
        status, out = run(
            ["bash", str(link_root / "scripts" / "link-skills.sh")],
            cwd=str(link_root),
            env={"HOME": str(home)},
        )
        if status == 0:
            fail("link-skills should refuse to overwrite a real file:\n%s" % out)
        if victim.read_text(encoding="utf-8") != "keep me\n":
            fail("link-skills overwrote a real file")

        misses = sweep(work / "sweep")
        if misses:
            fail("sweep missed %s banned comments" % misses)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("ok: setup-repo comment checker tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
