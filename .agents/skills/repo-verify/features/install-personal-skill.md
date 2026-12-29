# Install personal skill

Install personal skill lets a user install `setup-repo` globally with `npx skills add . --skill setup-repo -g` while a bare public `--list` still hides that skill.

## Sub-features

- `install-personal-hidden` keeps `setup-repo` off public `--list`.
- `install-personal-global` installs `setup-repo` into a temp `HOME`.
- `install-personal-files` requires `SKILL.md` plus executable `scripts/plan-setup.sh` for `setup-repo`.

## How to get to it (user POV)

- Run `npx skills add drewjs/skills --skill setup-repo -g`.
- Run `npx skills add . --list --no-telemetry` and confirm `setup-repo` is absent.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.
- The install target is a temp `HOME`, not this checkout and not the real user home.

- **Hide the personal skill.** Run `.agents/skills/repo-verify/helpers/drive.sh install-personal-skill`. The helper runs `npx skills add . --list --no-telemetry`. Stdout does not name `setup-repo`.
- **Install into a temp HOME.** The same drive runs `npx skills add <repo> --skill setup-repo -g -y --no-telemetry --agent cursor` with `HOME` set to a temp directory.
- **Confirm installed files.** The temp home contains `.agents/skills/setup-repo/SKILL.md` and executable `.agents/skills/setup-repo/scripts/plan-setup.sh`.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/install-personal-skill.txt`. The transcript shows the public list, the install command, and the installed files.

## Gotchas

- A global install writes under `$HOME/.agents/skills/`. Always override `HOME` with a temp directory.
- Installing into this checkout would mix personal skills with repo-local skills.
