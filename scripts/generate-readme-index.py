#!/usr/bin/env python3
"""Rewrite the README.md skills index from shipped SKILL.md frontmatter."""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
SOURCES = ROOT / "sources.json"
OVERRIDES = ROOT / "index-overrides.json"
CATALOG = ROOT / "skills" / "engineering" / "ask-drew" / "references" / "catalog.md"
START = "<!-- skills-index:start -->"
END = "<!-- skills-index:end -->"
TRACKS = (
    ("engineering", "Engineering", False),
    ("misc", "Misc", False),
    ("personal", "Personal", True),
)
INTRO = (
    "These split on one axis: who can invoke them. "
    "**User-invoked** skills run only when you type them. "
    "**Model-invoked** skills can also be reached for automatically when the task fits."
)
PERSONAL_NOTE = (
    "Install with `npx skills add drewjs/skills --skill <name> -g`. "
    "Hidden from a bare install and from `--list`."
)


def fail(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse_frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text()
    if not text.startswith("---"):
        fail(f"{path} missing frontmatter")
    parts = text.split("---", 2)
    if len(parts) < 3:
        fail(f"{path} missing frontmatter")

    name = ""
    description = ""
    disable_model = False
    for raw in parts[1].splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if indent != 0:
            continue
        line = raw.strip()
        if line.startswith("name:"):
            name = unquote(line.split(":", 1)[1])
        elif line.startswith("description:"):
            description = unquote(line.split(":", 1)[1])
        elif line.startswith("disable-model-invocation:"):
            disable_model = unquote(line.split(":", 1)[1]).lower() in {"true", "1", "yes"}

    if not name:
        fail(f"{path} missing required string frontmatter name")
    if not description:
        fail(f"{path} missing required string frontmatter description")
    dir_name = path.parent.name
    if name != dir_name:
        fail(f"{path} frontmatter name '{name}' != directory name '{dir_name}'")
    return {
        "name": name,
        "description": description.rstrip(),
        "invocation": "user" if disable_model else "model",
        "relpath": path.relative_to(ROOT).as_posix(),
    }


def vendored_names() -> set[str]:
    if not SOURCES.is_file():
        return set()
    try:
        data = json.loads(SOURCES.read_text())
    except json.JSONDecodeError as exc:
        fail(f"{SOURCES} is not valid JSON: {exc}")
    names: set[str] = set()
    for entry in data.get("skills", []):
        name = entry.get("name") if isinstance(entry, dict) else None
        if isinstance(name, str) and name.strip():
            names.add(name)
    return names


def load_overrides(skill_names: set[str]) -> dict[str, str]:
    if not OVERRIDES.is_file():
        return {}
    try:
        data = json.loads(OVERRIDES.read_text())
    except json.JSONDecodeError as exc:
        fail(f"{OVERRIDES} is not valid JSON: {exc}")
    if not isinstance(data, dict):
        fail(f"{OVERRIDES} must be an object of skill name to purpose")
    vendored = vendored_names()
    overrides: dict[str, str] = {}
    for name, purpose in data.items():
        if not isinstance(name, str) or not name.strip():
            fail(f"{OVERRIDES} keys must be skill names")
        if name not in skill_names:
            fail(f"index-overrides names missing skill '{name}'")
        if name not in vendored:
            fail(f"index-overrides '{name}' is not a vendored skill")
        if not isinstance(purpose, str) or not purpose.strip():
            fail(f"index-overrides '{name}' must be a non-empty purpose string")
        overrides[name] = purpose.strip()
    return overrides


def collect_skills() -> list[dict[str, str]]:
    skills: list[dict[str, str]] = []
    for track, _title, _personal in TRACKS:
        bucket = ROOT / "skills" / track
        if not bucket.is_dir():
            continue
        for skill_md in sorted(bucket.glob("*/SKILL.md")):
            skill = parse_frontmatter(skill_md)
            skill["track"] = track
            skills.append(skill)
    overrides = load_overrides({skill["name"] for skill in skills})
    for skill in skills:
        if skill["name"] in overrides:
            skill["description"] = overrides[skill["name"]]
    return skills


def render_group(title: str, skills: list[dict[str, str]]) -> list[str]:
    if not skills:
        return []
    lines = [f"**{title}**", ""]
    for skill in skills:
        description = skill["description"]
        if not description.endswith("."):
            description += "."
        lines.append(f"- **[{skill['name']}]({skill['relpath']})**: {description}")
    lines.append("")
    return lines


def render_index(skills: list[dict[str, str]]) -> str:
    lines = [INTRO, ""]
    for track, title, personal in TRACKS:
        track_skills = [skill for skill in skills if skill["track"] == track]
        if not track_skills:
            continue
        lines.extend([f"### {title}", ""])
        if personal:
            lines.extend([PERSONAL_NOTE, ""])
        user = sorted(
            (skill for skill in track_skills if skill["invocation"] == "user"),
            key=lambda skill: skill["name"],
        )
        model = sorted(
            (skill for skill in track_skills if skill["invocation"] == "model"),
            key=lambda skill: skill["name"],
        )
        lines.extend(render_group("User-invoked", user))
        lines.extend(render_group("Model-invoked", model))
    return "\n".join(lines).rstrip() + "\n"


def render_catalog(skills: list[dict[str, str]]) -> str:
    lines = [
        "# Catalog",
        "",
        "Generated by `scripts/generate-readme-index.py` from the same skill data as the README index.",
        "Do not edit by hand.",
        "",
        "Public skills install with `npx skills add drewjs/skills`.",
        "A bare install takes every public skill. Install one public skill with `npx skills add drewjs/skills --skill <name>`.",
        "",
    ]
    for track, title, personal in TRACKS:
        track_skills = [skill for skill in skills if skill["track"] == track]
        if not track_skills:
            continue
        lines.extend([f"## {title}", ""])
        if personal:
            lines.extend(
                [
                    "Personal skills set `metadata.internal: true`.",
                    "Install one with `npx skills add drewjs/skills --skill <name> -g`.",
                    "A bare install and `--list` hide them.",
                    "",
                ]
            )
        user = sorted(
            (skill for skill in track_skills if skill["invocation"] == "user"),
            key=lambda skill: skill["name"],
        )
        model = sorted(
            (skill for skill in track_skills if skill["invocation"] == "model"),
            key=lambda skill: skill["name"],
        )
        for group_title, group in (("User-invoked", user), ("Model-invoked", model)):
            if not group:
                continue
            lines.extend([f"### {group_title}", ""])
            for skill in group:
                description = skill["description"]
                if not description.endswith("."):
                    description += "."
                track_label = "personal" if personal else "public"
                invoke_label = "user-invoked" if skill["invocation"] == "user" else "model-invoked"
                lines.append(
                    f"- `{skill['name']}` ({track_label}, {invoke_label}): {description}"
                )
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def catalog_wanted() -> bool:
    return (ROOT / "skills" / "engineering" / "ask-drew").is_dir()


def sync_text(path: Path, expected: str, check: bool, stale_message: str) -> bool:
    current = path.read_text() if path.is_file() else ""
    if current == expected:
        return False
    if check:
        sys.stderr.writelines(
            difflib.unified_diff(
                current.splitlines(keepends=True),
                expected.splitlines(keepends=True),
                fromfile=str(path.relative_to(ROOT)),
                tofile=f"{path.relative_to(ROOT)} (generated)",
            )
        )
        fail(stale_message)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(expected)
    return True


def replace_block(readme: str, block: str) -> str:
    if readme.count(START) != 1 or readme.count(END) != 1:
        fail("README.md must contain exactly one skills-index start marker and one end marker")
    start = readme.index(START)
    end = readme.index(END)
    if end < start:
        fail("README.md skills-index markers are out of order")
    return f"{readme[:start]}{START}\n{block}{END}{readme[end + len(END):]}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 when README.md does not match the generated index",
    )
    args = parser.parse_args()

    if not README.is_file():
        fail(f"missing {README}")
    skills = collect_skills()
    current = README.read_text()
    expected = replace_block(current, render_index(skills))
    readme_changed = current != expected
    catalog_changed = False
    if catalog_wanted():
        catalog_changed = sync_text(
            CATALOG,
            render_catalog(skills),
            args.check,
            "ask-drew catalog is out of date; run scripts/generate-readme-index.py",
        )
    if args.check:
        if readme_changed:
            sys.stderr.writelines(
                difflib.unified_diff(
                    current.splitlines(keepends=True),
                    expected.splitlines(keepends=True),
                    fromfile="README.md",
                    tofile="README.md (generated)",
                )
            )
            fail("README.md skills index is out of date; run scripts/generate-readme-index.py")
        print("ok: README skills index is current")
        if catalog_wanted():
            print("ok: ask-drew catalog is current")
        return
    if readme_changed:
        README.write_text(expected)
        print("updated: README.md skills index")
    else:
        print("ok: README skills index is current")
    if catalog_wanted():
        if catalog_changed:
            print("updated: ask-drew catalog")
        else:
            print("ok: ask-drew catalog is current")


if __name__ == "__main__":
    main()
