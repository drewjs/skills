#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import tempfile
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
        status, out = check(allowed)
        if status != 0:
            fail("allowed forms should pass:\n%s" % out)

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
        ci = (install_repo / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        if "scripts/check-comments.mjs" not in ci:
            fail("install did not wire CI")

        help_status, help_out = run(["node", str(CHECKER), "--help"], cwd=str(ROOT))
        if help_status != 0 or "--ratchet-against" not in help_out:
            fail("--help should document --ratchet-against:\n%s" % help_out)

        ratchet = make_repo(work / "ratchet")
        write(ratchet / "src" / "ok.ts", "const n = 1;\n")
        run(["git", "init"], cwd=str(ratchet))
        run(["git", "config", "user.email", "eval@example.com"], cwd=str(ratchet))
        run(["git", "config", "user.name", "eval"], cwd=str(ratchet))
        run(["git", "add", "comments.json", "comments-baseline.json", "src/ok.ts", "package.json"], cwd=str(ratchet))
        status, out = run(["git", "commit", "-m", "base"], cwd=str(ratchet))
        if status != 0:
            fail("ratchet fixture commit failed:\n%s" % out)
        write(ratchet / "src" / "ok.ts", "const n = 1; // grown\n")
        status, out = run(
            ["node", str(CHECKER), "--root", str(ratchet), "--ratchet-against", "HEAD"],
            cwd=str(ratchet),
        )
        if status == 0:
            fail("--ratchet-against should fail when findings grew:\n%s" % out)
        write(ratchet / "src" / "ok.ts", "const n = 1;\n")
        status, out = run(
            ["node", str(CHECKER), "--root", str(ratchet), "--ratchet-against", "HEAD"],
            cwd=str(ratchet),
        )
        if status != 0:
            fail("--ratchet-against should pass when findings did not grow:\n%s" % out)

        misses = sweep(work / "sweep")
        if misses:
            fail("sweep missed %s banned comments" % misses)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("ok: setup-repo comment checker tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
