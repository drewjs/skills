#!/usr/bin/env python3
"""Rewrite the README.md skills index from shipped SKILL.md frontmatter."""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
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
    current = README.read_text()
    expected = replace_block(current, render_index(collect_skills()))
    if args.check:
        if current != expected:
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
        return
    if current != expected:
        README.write_text(expected)
        print("updated: README.md skills index")
        return
    print("ok: README skills index is current")


if __name__ == "__main__":
    main()
