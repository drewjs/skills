# Install personal skill

Install personal skill lets a user install `setup-repo` and `writing-for-agents` globally with `npx skills add . --skill <name> -g` while a bare public `--list` still hides those skills.

## Sub-features

- `install-personal-hidden` keeps `setup-repo` and `writing-for-agents` off public `--list`.
- `install-personal-global` installs `setup-repo` and `writing-for-agents` into a temp `HOME`.
- `install-personal-files` requires `SKILL.md` plus executable `scripts/plan-setup.sh`, `scripts/check-comments.mjs`, and `scripts/install-comments.sh` for `setup-repo`, and `SKILL.md` plus `SKILL-MECHANICS.md` for `writing-for-agents`.

## How to get to it (user POV)

- Run `npx skills add drewjs/skills --skill setup-repo -g`.
- Run `npx skills add drewjs/skills --skill writing-for-agents -g`.
- Run `npx skills add . --list --no-telemetry` and confirm `setup-repo` and `writing-for-agents` are absent.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.
- The install target is a temp `HOME`, not this checkout and not the real user home.

- **Hide the personal skill.** Run `.agents/skills/repo-verify/helpers/drive.sh install-personal-skill`. The helper runs `npx skills add . --list --no-telemetry`. Stdout does not name `setup-repo` or `writing-for-agents`.
- **Install into a temp HOME.** The same drive runs `npx skills add <repo> --skill setup-repo -g -y --no-telemetry --agent cursor` and `npx skills add <repo> --skill writing-for-agents -g -y --no-telemetry --agent cursor` with `HOME` set to a temp directory.
- **Confirm installed files.** The temp home contains `.agents/skills/setup-repo/SKILL.md` and executable `.agents/skills/setup-repo/scripts/plan-setup.sh`, `.agents/skills/setup-repo/scripts/check-comments.mjs`, and `.agents/skills/setup-repo/scripts/install-comments.sh`. A second temp home contains `.agents/skills/writing-for-agents/SKILL.md` and `.agents/skills/writing-for-agents/SKILL-MECHANICS.md`.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/install-personal-skill.txt`. The transcript shows the public list, the install command, and the installed files.

## Gotchas

- A global install writes under `$HOME/.agents/skills/`. Always override `HOME` with a temp directory.
- Installing into this checkout would mix personal skills with repo-local skills.
