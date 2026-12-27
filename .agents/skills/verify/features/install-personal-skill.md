# Install personal skill

Install personal skill lets a user install `repo-doctor` globally with `npx skills add . --skill repo-doctor -g` while a bare public `--list` still hides that skill.

## Sub-features

- `install-personal-hidden` keeps `repo-doctor` off public `--list`.
- `install-personal-global` installs `repo-doctor` into a temp `HOME`.
- `install-personal-files` requires `SKILL.md` and `scripts/audit-repo.sh` in that install.

## How to get to it (user POV)

- Run `npx skills add drewjs/skills --skill repo-doctor -g`.
- Run `npx skills add . --list --no-telemetry` and confirm `repo-doctor` is absent.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.
- The install target is a temp `HOME`, not this checkout and not the real user home.

- **Hide the personal skill.** Run `.agents/skills/verify/helpers/drive.sh install-personal-skill`. The helper runs `npx skills add . --list --no-telemetry`. Stdout does not name `repo-doctor`.
- **Install into a temp HOME.** The same drive runs `npx skills add <repo> --skill repo-doctor -g -y --no-telemetry --agent cursor` with `HOME` set to a temp directory.
- **Confirm installed files.** The temp home contains `.agents/skills/repo-doctor/SKILL.md` and executable `.agents/skills/repo-doctor/scripts/audit-repo.sh`.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/install-personal-skill.txt`. The transcript shows the public list, the install command, and the installed files.

## Gotchas

- A global install writes under `$HOME/.agents/skills/`. Always override `HOME` with a temp directory.
- Installing into this checkout would mix personal skills with repo-local skills.
