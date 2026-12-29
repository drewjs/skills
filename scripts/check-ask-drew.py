#!/usr/bin/env python3
"""Validate the ask-drew skill, catalog, references, and names."""

from __future__ import annotations

import importlib.machinery
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "engineering" / "ask-drew"
SKILL_MD = SKILL_DIR / "SKILL.md"
REFS = SKILL_DIR / "references"
CATALOG = REFS / "catalog.md"
RESERVED = ROOT / "reserved.txt"
README = ROOT / "README.md"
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
NEEDED_REFS = (
    "catalog.md",
    "workflow.md",
    "routing.md",
    "pstack.md",
    "scaling.md",
    "facts.md",
)
REF_MENTION_RE = re.compile(r"`references/([A-Za-z0-9._-]+\.md)`")
TARGET_READ_RE = re.compile(
    r"(?i)(?:target `SKILL\.md`|skill's `SKILL\.md`|"
    r"read (?:only )?(?:a |the )?target skill)"
)
CONDITIONAL_READ_RE = re.compile(
    r"(?i)only (?:when|if).{0,120}(?:already|installed|on disk|listing|skill director)"
)
FACT_HEADING_RE = re.compile(r"^## ([a-z0-9-]+)\s*$", re.M)
FACT_NEEDS_RE = re.compile(r"(?im)^- Needs:")
FACT_WRITES_RE = re.compile(r"(?im)^- (?:Writes|Returns):")
FACT_EDITS_RE = re.compile(r"(?im)^- Edits files:")
FACT_AVOID_RE = re.compile(r"(?im)^- Do not use:")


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
    if text.count("references/catalog.md") != 1:
        fail("ask-drew SKILL.md must mention references/catalog.md once")
    if "references/workflow.md" not in text:
        fail("ask-drew SKILL.md must mention references/workflow.md")
    if "references/facts.md" not in text:
        fail("ask-drew SKILL.md must mention references/facts.md")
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
        if rel.startswith("skills/engineering/ask-drew/"):
            if CURSOR_RE.search(text):
                fail(f"cursor naming in {rel}")
            if path.name != "SKILL.md" and re.search(r"(?i)\bdrew\b", text) and "ask-drew" not in text:
                fail(f"person name outside README Credits: {rel}")


def check_no_plugin_dir() -> None:
    plugin_dir = ROOT / ".claude-plugin"
    if plugin_dir.exists():
        fail(".claude-plugin is not supported; this repo ships through the skills CLI only")


def skill_docs() -> list[Path]:
    return [SKILL_MD, *sorted(REFS.glob("*.md"))]


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [part.strip() for part in parts if part.strip()]


def check_self_contained() -> None:
    skill = SKILL_MD.read_text()
    lower = skill.lower()
    if "do not search the web" not in lower:
        fail("ask-drew SKILL.md must say not to search the web for skill files")
    if "wider filesystem" not in lower:
        fail("ask-drew SKILL.md must say not to search the wider filesystem for skill files")
    if "do not recurse" not in lower:
        fail("ask-drew SKILL.md must list installed skill directories without recursing")
    if ".agents/skills/" not in skill:
        fail("ask-drew SKILL.md must name .agents/skills/ as an install directory")
    for path in skill_docs():
        text = path.read_text()
        rel = path.relative_to(ROOT)
        for sentence in sentences(text):
            if not TARGET_READ_RE.search(sentence):
                continue
            if CONDITIONAL_READ_RE.search(sentence):
                continue
            fail(
                "skill text requires a target file that may be missing in %s: %s"
                % (rel, sentence)
            )
        if re.search(r"(?i)\bfind\b.{0,40}(?:SKILL\.md|skill files)", text):
            fail(f"{rel} tells the agent to search for skill files")
        if re.search(r"(?i)recursive(?:ly)? search", text):
            fail(f"{rel} tells the agent to search recursively for skill files")


def catalog_skill_names() -> list[str]:
    names: list[str] = []
    for bucket in ("engineering", "misc", "personal"):
        base = ROOT / "skills" / bucket
        if not base.is_dir():
            continue
        for skill_md in sorted(base.glob("*/SKILL.md")):
            names.append(skill_md.parent.name)
    return names


def fact_sections(text: str) -> dict[str, str]:
    matches = list(FACT_HEADING_RE.finditer(text))
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[match.group(1)] = text[start:end]
    return sections


def check_facts() -> None:
    path = REFS / "facts.md"
    if not path.is_file():
        fail("missing ask-drew facts.md")
    text = path.read_text()
    sections = fact_sections(text)
    for name in catalog_skill_names():
        body = sections.get(name)
        if body is None:
            fail(f"facts.md missing entry for catalog skill `{name}`")
        if not FACT_NEEDS_RE.search(body):
            fail(f"facts.md `{name}` must say what it needs")
        if not FACT_WRITES_RE.search(body):
            fail(f"facts.md `{name}` must say what it writes or returns")
        if not FACT_EDITS_RE.search(body):
            fail(f"facts.md `{name}` must say whether it edits files")
        if not FACT_AVOID_RE.search(body):
            fail(f"facts.md `{name}` must say when not to use it")


def required_reads(skill_dir: Path) -> list[str]:
    required = ["SKILL.md"]
    for path in [skill_dir / "SKILL.md", *sorted((skill_dir / "references").glob("*.md"))]:
        if not path.is_file():
            continue
        for match in REF_MENTION_RE.finditer(path.read_text()):
            rel = "references/" + match.group(1)
            if rel not in required:
                required.append(rel)
    return required


def check_partial_install_reads() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="ask-drew-partial."))
    try:
        dest = tmp / ".agents" / "skills" / "ask-drew"
        shutil.copytree(SKILL_DIR, dest)
        for rel in required_reads(dest):
            if not (dest / rel).is_file():
                fail(
                    "partial ask-drew install is missing a file the skill text tells an agent to read: %s"
                    % rel
                )
        for path in [dest / "SKILL.md", *sorted((dest / "references").glob("*.md"))]:
            for sentence in sentences(path.read_text()):
                if TARGET_READ_RE.search(sentence) and not CONDITIONAL_READ_RE.search(
                    sentence
                ):
                    fail(
                        "partial install text still requires a target SKILL.md that is not installed"
                    )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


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
    check_self_contained()
    check_facts()
    check_partial_install_reads()
    check_catalog_current()
    check_pstack_reserved(reserved)
    for path in [SKILL_MD, *sorted(REFS.glob("*.md"))]:
        check_links(path)
        check_names(path, skills, reserved)
    check_person_and_cursor()
    check_no_plugin_dir()
    print("ok: ask-drew checks passed")


if __name__ == "__main__":
    main()
