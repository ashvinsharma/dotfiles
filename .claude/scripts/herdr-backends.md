# Herdr backends: app vs TUI

Two front ends run agents in tabs, with different CLIs. Run `herdr-where` first; it prints `app`, `tui` or `none`
(`--json` adds the terminal/pane id). Never guess: on `none`, say so and stop (or skip the tab step).

| Action | `app` (herdr-core) | `tui` |
|---|---|---|
| new tab with agent | `herdr-app do tab.new '{"name":…,"folder":…,"argv":[…],"task":…,"focus":false}'` → `{tab, terminal}` | `herdr tab create --cwd … --label …`, then `herdr agent start <name> --kind claude --pane <p> -- <args>` |
| list tabs | `herdr-app ls` (spaces › tabs › terminals) | `herdr tab list` |
| list agents | `hc ls` (launch `cwd` only) + `hc get <t>` (`foreground.cwd` = current folder) | `herdr agent list` |
| one agent | `hc get <t>` | `herdr agent get <id>` |
| read screen | `hc read <t>` | `herdr agent read <id>` / `herdr pane read` |
| send prompt | `hc send <t> "<text>"` | `herdr agent prompt <id> "<text>"` |
| keys | `hc keys <t> <key>` | `herdr agent send-keys <id> <key>` |
| rename tab | `herdr-app do tab.rename '{"id":…,"name":…}'` | `herdr tab rename` |
| close tab | `herdr-app do tab.close '{"id":…,"confirmed":true}'` (without `confirmed` the app asks in a dialog) | `herdr tab close <id>` |
| focus | `herdr-app do agent.focus '{"terminal":"t7"}'` (or `tab.select '{"id":…}'`) | `herdr tab focus <id>` / `herdr agent focus` |
| "which agent am I" | `$HC_TERMINAL_ID` (a terminal address, not a pane id) | `$HERDR_PANE_ID` |

Notes
- Tab ids come from `herdr-app ls` (app) / `herdr tab list` (tui). Terminal addresses (`t7`) are `hc` ids.
- The app has no `env` option on `tab.new`: wrap the argv (`["env","K=V","claude",…]`).
- The app does not expose Claude's session id. `hooks/herdr-app-session.sh` labels the terminal
  `claude.session=<id>` at SessionStart (`hc label`), and `hc get <t>` returns it under `labels`.
- Scripts share `herdr_backend.py` (python) or the same `HERDR_WHERE` / `HC_CMD` / `HERDR_APP_CMD` / `HERDR_CMD`
  environment seams (bash) so tests run against fake binaries. `HERDR_WHERE=app|tui|none` skips `herdr-where`.
- `hc --help`, `hc --skill`, `herdr-app commands`, `herdr --help` list the exact flags.
