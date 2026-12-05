#!/bin/bash
# SessionStart hook for the Herdr APP (herdr-core): record this Claude session's id on the terminal as the
# label `claude.session=<id>`, so `hc get` / herdr_backend.agents() can read it back (wnotes resume/stamp).
# The app exposes no session id of its own; the TUI gets it from herdr-agent-state.sh, which is a no-op here
# (it needs HERDR_ENV) — and that file is managed by herdr, so this sibling hook carries the app side.
# Silent on any failure, always exits 0. Invoked as `bash ~/.claude/hooks/herdr-app-session.sh`.
[ -n "${HC_TERMINAL_ID:-}" ] || exit 0
command -v hc >/dev/null 2>&1 || exit 0
PY=$(command -v python3) || exit 0
# Main session only (a subagent's hook input carries agent_id); the id comes from the hook's stdin JSON.
sid=$("$PY" -I -c '
import json, sys
try:
    d = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
if d.get("hook_event_name") == "SessionStart" and not d.get("agent_id"):
    s = d.get("session_id")
    if isinstance(s, str) and s.replace("-", "").isalnum():
        print(s)
' 2>/dev/null) || exit 0
[ -n "$sid" ] || exit 0
hc label "$HC_TERMINAL_ID" "claude.session=$sid" >/dev/null 2>&1
exit 0
