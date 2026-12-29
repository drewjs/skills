#!/usr/bin/env python3
"""Validate the ask-drew skill, catalog, references, plugin lists, and names."""

from __future__ import annotations

import importlib.machinery
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "engineering" / "ask-drew"
SKILL_MD = SKILL_DIR / "SKILL.md"
REFS = SKILL_DIR / "references"
CATALOG = REFS / "catalog.md"
RESERVED = ROOT / "reserved.txt"
README = ROOT / "README.md"
PLUGIN = ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
SOURCES = ROOT / "sources.json"

LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
TICK_RE = re.compile(r"`([a-z0-9][a-z0-9.*-]*)`")
PERSON_RE = re.compile(
    r"(?i)\b(?:Addy Osmani|Osmani|Boris Cherny|Cherny|Lauren Tan|"
    r"Matt Pocock|Pocock|Andrew Galvan|Galvan|Dex Horthy|Horthy|"
    r"Matt\b|Lauren\b|Boris\b|Addy\b)\b"
)
POTETO_PERSON_RE = re.compile(r"(?i)(?<![\w-])poteto(?!-mode|-help|-agent)(?![\w-])")
CURSOR_RE = re.compile(r"(?i)cursor")
PUBLIC_BUCKETS = ("engineering", "misc")
NEEDED_REFS = ("catalog.md", "workflow.md", "routing.md", "pstack.md", "scaling.md")


def fail(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def reserved_names() -> set[str]:
    names: set[str] = set()
    for line in RESERVED.read_text().splitlines():
        if line and not line.startswith("#"):
            names.add(line)
    return names


def repo_skills() -> set[str]:
    names: set[str] = set()
    for bucket in ("engineering", "misc", "personal"):
        base = ROOT / "skills" / bucket
        if not base.is_dir():
            continue
        for skill_md in base.glob("*/SKILL.md"):
            names.add(skill_md.parent.name)
    local = ROOT / ".agents" / "skills"
    if local.is_dir():
        for skill_md in local.glob("*/SKILL.md"):
            names.add(skill_md.parent.name)
    return names


def public_skill_paths() -> list[str]:
    paths: list[str] = []
    for bucket in PUBLIC_BUCKETS:
        base = ROOT / "skills" / bucket
        if not base.is_dir():
            continue
        for skill_md in sorted(base.glob("*/SKILL.md")):
            paths.append(f"./skills/{bucket}/{skill_md.parent.name}")
    return paths


def vendored_roots() -> list[Path]:
    roots: list[Path] = []
    if not SOURCES.is_file():
        return roots
    data = json.loads(SOURCES.read_text())
    for entry in data.get("skills", []):
        dest = entry.get("dest") if isinstance(entry, dict) else None
        if isinstance(dest, str) and dest.strip():
            roots.append((ROOT / dest).resolve())
    return roots


def is_vendored(path: Path) -> bool:
    resolved = path.resolve()
    for root in vendored_roots():
        try:
            resolved.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def readme_without_credits() -> str:
    text = README.read_text()
    marker = "\n## Credits\n"
    if marker not in text:
        fail("README.md missing Credits section")
    return text.split(marker, 1)[0]


def check_skill_shape() -> None:
    if not SKILL_MD.is_file():
        fail(f"missing {SKILL_MD.relative_to(ROOT)}")
    text = SKILL_MD.read_text()
    lines = text.splitlines()
    if not 25 <= len(lines) <= 35:
        fail(f"ask-drew SKILL.md has {len(lines)} lines; need 25 to 35")
    if "disable-model-invocation: true" not in text:
        fail("ask-drew SKILL.md missing disable-model-invocation: true")
    if "optional" not in text.lower():
        fail("ask-drew SKILL.md must say the workflow is optional")
    if "nothing" not in text.lower() or "fits" not in text.lower():
        fail("ask-drew SKILL.md must say when nothing fits")
    if "unless the user asks" not in text.lower():
        fail("ask-drew SKILL.md must not start the work unless asked")
    for name in NEEDED_REFS:
        path = REFS / name
        if not path.is_file():
            fail(f"missing {path.relative_to(ROOT)}")
    workflow = (REFS / "workflow.md").read_text().lower()
    if "optional" not in workflow:
        fail("workflow.md must say the workflow is optional")
    if "human" not in workflow:
        fail("workflow.md must keep a human in the loop early")
    if "delegate" not in workflow:
        fail("workflow.md must delegate after goals and principles are evaluated")


def check_links(path: Path) -> None:
    text = path.read_text()
    for match in LINK_RE.finditer(text):
        target = match.group(1).split("#", 1)[0].strip()
        if not target or target.startswith(("http://", "https://", "mailto:")):
            continue
        dest = (path.parent / target).resolve()
        if not dest.exists():
            fail(f"broken link in {path.relative_to(ROOT)}: {target}")


def known_name(name: str, skills: set[str], reserved: set[str]) -> bool:
    if name in skills or name in reserved:
        return True
    if name.endswith("-*") and name[:-1] == "principle-":
        return True
    if name.startswith("principle-"):
        return True
    return False


def check_names(path: Path, skills: set[str], reserved: set[str]) -> None:
    text = path.read_text()
    for match in TICK_RE.finditer(text):
        name = match.group(1)
        if name in {"npx", "skills", "metadata.internal"}:
            continue
        if "-" not in name and name not in skills and name not in reserved:
            continue
        if not known_name(name, skills, reserved):
            fail(f"unknown skill name `{name}` in {path.relative_to(ROOT)}")


def check_pstack_reserved(reserved: set[str]) -> None:
    path = REFS / "pstack.md"
    text = path.read_text()
    for match in TICK_RE.finditer(text):
        name = match.group(1)
        if name in {"pstack", "verify", "repo-verify", "ask-drew", "setup-repo"}:
            continue
        if name in repo_skills():
            continue
        if name.endswith("-*"):
            prefix = name[:-1]
            if prefix != "principle-":
                fail(f"pstack.md names unknown prefix `{name}`")
            continue
        if name.startswith("principle-"):
            if name not in reserved:
                fail(f"pstack name `{name}` is absent from reserved.txt")
            continue
        if "-" in name or name in reserved:
            if name not in reserved:
                fail(f"pstack name `{name}` is absent from reserved.txt")


def check_person_and_cursor() -> None:
    scan: list[tuple[Path, str]] = []
    scan.append((README, readme_without_credits()))
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        parts = set(rel.parts)
        if parts & {".git", "node_modules", ".scratch", "__pycache__"}:
            continue
        if path == README:
            continue
        if is_vendored(path):
            continue
        if path.suffix.lower() not in {".md", ".json", ".txt", ".yml", ".yaml"}:
            continue
        scan.append((path, path.read_text(errors="replace")))
    for path, text in scan:
        if PERSON_RE.search(text) or POTETO_PERSON_RE.search(text):
            fail(f"person name outside README Credits: {path.relative_to(ROOT)}")
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith("skills/engineering/ask-drew/") or rel.startswith(".claude-plugin/"):
            if CURSOR_RE.search(text):
                fail(f"cursor naming in {rel}")
            if path.name != "SKILL.md" and re.search(r"(?i)\bdrew\b", text) and "ask-drew" not in text:
                fail(f"person name outside README Credits: {rel}")


def check_plugin() -> None:
    if not PLUGIN.is_file():
        fail("missing .claude-plugin/plugin.json")
    if not MARKETPLACE.is_file():
        fail("missing .claude-plugin/marketplace.json")
    plugin = json.loads(PLUGIN.read_text())
    market = json.loads(MARKETPLACE.read_text())
    skills = plugin.get("skills")
    if not isinstance(skills, list) or not skills:
        fail("plugin.json skills must be a non-empty array")
    plugins = market.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        fail("marketplace.json plugins must be a non-empty array")
    entry = plugins[0]
    if not isinstance(entry, dict):
        fail("marketplace plugin entry must be an object")
    if entry.get("skills") != skills:
        fail("marketplace plugin entry skills must match plugin.json skills")
    expected = public_skill_paths()
    if skills != expected:
        fail("plugin.json skills must list every public skill path")
    version = plugin.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        fail("plugin.json version must be major.minor.patch")


def check_catalog_current() -> None:
    if not CATALOG.is_file():
        fail("missing ask-drew catalog.md")
    loader = importlib.machinery.SourceFileLoader(
        "generate_readme_index", str(ROOT / "scripts" / "generate-readme-index.py")
    )
    gen = loader.load_module()
    expected = gen.render_catalog(gen.collect_skills())
    if CATALOG.read_text() != expected:
        fail("ask-drew catalog is out of date; run scripts/generate-readme-index.py")
    text = CATALOG.read_text()
    public_and_personal = set()
    for bucket in ("engineering", "misc", "personal"):
        base = ROOT / "skills" / bucket
        if not base.is_dir():
            continue
        for skill_md in base.glob("*/SKILL.md"):
            public_and_personal.add(skill_md.parent.name)
    for name in sorted(public_and_personal):
        if f"`{name}`" not in text:
            fail(f"catalog.md missing skill `{name}`")
    if "experimental" in text.lower():
        fail("catalog.md must not list experimental skills")


def main() -> None:
    check_skill_shape()
    skills = repo_skills()
    reserved = reserved_names()
    check_catalog_current()
    check_pstack_reserved(reserved)
    for path in [SKILL_MD, *sorted(REFS.glob("*.md"))]:
        check_links(path)
        check_names(path, skills, reserved)
    check_person_and_cursor()
    check_plugin()
    print("ok: ask-drew checks passed")


if __name__ == "__main__":
    main()
