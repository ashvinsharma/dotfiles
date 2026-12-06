# STATUS: Herdr app + TUI port

11 local commits on `master` (`9b82d9a..HEAD`), nothing pushed. Command table: `.claude/scripts/herdr-backends.md`.

## What changed

| Commit | Change |
|---|---|
| `0184e13` | Added `herdr-where` (it was untracked), `scripts/herdr_backend.py` (shared app/TUI layer: tabs, agents, focus, close, prompt, open claude tab) and `herdr-backends.md` (the table the SKILL.md files link to). |
| `4e79613` | New `hooks/herdr-app-session.sh`: labels the app terminal `claude.session=<id>` at SessionStart (`hc` exposes no session id). |
| `9a28220` | `wnotes`: `open_agent`, `find_tab`, `stamp`, `resume`, `start`, `briefing` go through the backend. Default tab label comes from `tab-name <url>`; `--label` wins (`resume` got `--label` too). `--briefing` bug fixed. |
| `5e310bc` | `mr_status.py`: tab column via the backend. Fixtures accept app (`herdr-app-ls.json` + `hc-get-<t>.json`) or TUI shapes and never call a live Herdr. |
| `9641e3a` | `cleanup`: `worktree-audit --tabs` lists from either backend and prints the matching close command. `tab_matches` now accepts `runner!101 · Title`. |
| `5c04e72` `9faf9f2` `749037d` `e50e80a` | SKILL.md text (start-work, resume-work, checkpoint/FORMAT.md, mr-status incl. `allowed-tools`). cleanup's SKILL.md is in `9641e3a`. |
| `7994bdb` `6d3bf9c` | Backend fixes found while testing (readiness check, pure normalizers). |

Behaviour on `none`: `wnotes start` finishes worktree/note/index, skips the tab, exit 3. `wnotes resume` stops, exit 1. `briefing` prints `tab: unknown`. `mr_status` leaves the tab column to the notes index and warns. `worktree-audit --tabs` prints a skip note.

## Tested

Fake binaries (`python3 -I` unless noted): `scripts/test_herdr_backend.py` (23), `scripts/test_wnotes_herdr.py` (24), `skills/mr-status/scripts/test_mr_status_herdr.py` (10), `bash skills/cleanup/tests/run-tests.sh` (139, was 116; the old `--tabs` test needed `HERDR_WHERE=tui` pinned). Mutation checks: the `--briefing` test fails on the old line, the label tests fail on the old `!iid$` anchor.

Real app (this machine): `wnotes start` into a scratch repo/notes root (tab opened, trust dialog detected and not answered, tab found by label and by cwd), `resume` and `--briefing` on a live tab, `open_claude_tab` with a prompt in a trusted folder (1.1 s), `prompt`/`read_screen`/`focus_tab`/`close_tab` on a throwaway `cat` tab, the session hook on a throwaway tab, `mr_status collect` (tab column found both open MRs), `worktree-audit --tabs`, `resume --dry-run`/`--briefing` on a real note. The real `tab-name` helper (MR URL and `work_items` URL both parse; `wnotes start --dry-run` shows `runner!7960 · Honour separate protected caches`) and `open_claude_tab` with no prompt (1.6 s, no warning). Every throwaway tab was closed.

Real TUI server (read-only, simulated via `HERDR_ENV=1 HERDR_PANE_ID=w3:p9V`, `HC_TERMINAL_ID` unset): `herdr-where`, tab/agent listing, `wnotes resume --dry-run`, `mr_status collect`.

## Not tested

- TUI write paths on a real server (`tab create`, `agent start`, `agent prompt`, `tab focus`, `tab close`): fake only.
- App `wnotes stamp` writing a live `claude.session` label into the index: only against fakes (the label itself is verified end to end, below).
- `hc send` to a real idle Claude agent (`resume --prompt`): `hc send` checked on a `cat` terminal, not on Claude.

## Deviations from the brief

- Item 4: `hooks/herdr-agent-state.sh` is not edited. Its only diff is herdr's own `INTEGRATION_VERSION` 10 → 11 (no hand edits), the header says herdr overwrites it, and it already exits in the app (needs `HERDR_ENV`). The app side is the new sibling hook. The 10 → 11 bump is still uncommitted.
- The brief said to link the table, not duplicate it. `checkpoint/FORMAT.md`, `mr-status/SKILL.md` and `cleanup/SKILL.md` link it but also name the commands their scripts run internally (what the script does, not what to type).
- Added a shared module and a durable table, because the brief itself is untracked and nothing else could be linked.
- `cmd_stamp` was ported too (not on the list): it read `HERDR_PANE_ID`.
- Proposed app close lines carry `"confirmed":true` (without it the app opens a dialog). They are only run after your ok.

## Known gaps

- `tab_matches` ignores the project prefix: `runner!101` and `taskscaler!101` both match a finished iid 101. Pre-existing.
- Live `~/.claude/settings.json` allows `Bash(herdr agent prompt:*)` and soft-denies `herdr tab close` without `/checkpoint`. There is no `hc send` / `herdr-app do tab.close` equivalent, so those guards do not cover the app.
- `~/.claude/CLAUDE.md` still says `herdr tab close <id>` and `herdr agent list` (you said you are doing that).

## ❌ Needs you

- Decide on the two settings.json guards above for the app.

## Update: session hook registered, CLAUDE.md updated

`herdr-app-session.sh` is registered in `~/.claude/settings.json` and the repo copy (only that entry; the two files still differ elsewhere, as before). A real agent tab opened afterwards returned its session id from the label (`open_claude_tab` -> `session_id` set). `.claude/CLAUDE.md` (what `~/.claude/CLAUDE.md` links to) now has the `herdr-where` rule and a when-to-use table for app vs TUI, replacing the hard-coded `herdr tab close` / `herdr agent list`.
