#!/usr/bin/env python3
"""herdr_backend — one interface over the two Herdr front ends: the app (herdr-core: `hc` + `herdr-app`) and the TUI (`herdr`).

`where()` says which one this process runs in (via `herdr-where`: "app" | "tui" | "none"). Every function here
branches on it, so callers (wnotes, mr_status, …) keep one code path. The command table lives in herdr-backends.md.

Normalised shapes (same keys in both backends):
  tab    {tab_id, label, status}
  agent  {ref, id, name, tab_id, cwd, status, session_id, app}
         ref = what prompt()/read() take (TUI agent name, app terminal address)
         id  = what identifies "me" (TUI pane id, app terminal address)
         cwd = the CURRENT folder (`hc ls` only has the launch folder, so the app path uses `hc get`)

Test seams (env): HERDR_WHERE=app|tui|none skips herdr-where; HERDR_CMD / HC_CMD / HERDR_APP_CMD replace the
binaries (shell-split, e.g. "python3 fake.py"). Nothing here is Claude-specific except open_claude_tab().
Session id in the app: hc exposes none, so a SessionStart hook (hooks/herdr-app-session.sh) labels the terminal
`claude.session=<id>` and agents() reads it back.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import time

HERE = os.path.dirname(os.path.realpath(__file__))
SESSION_LABEL = "claude.session"
STATUS_RANK = ["blocked", "working", "idle", "done"]


class BackendError(Exception):
    pass


# ---------------------------------------------------------------- plumbing

def _cmd(env, default):
    return shlex.split(os.environ.get(env) or default)


def _run(argv, check=True, timeout=60):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise BackendError("%s not found on PATH" % argv[0])
    except subprocess.TimeoutExpired:
        raise BackendError("%s timed out after %ds" % (" ".join(argv[:3]), timeout))
    if check and p.returncode:
        raise BackendError("%s failed: %s" % (" ".join(argv[:4]), (p.stderr or p.stdout).strip()[:400]))
    return p


def _loads(text):
    try:
        v = json.loads(text)
        return v if isinstance(v, (dict, list)) else {}
    except ValueError:
        return {}


def where():
    """'app', 'tui' or 'none'. HERDR_WHERE overrides (test seam); otherwise herdr-where decides."""
    forced = os.environ.get("HERDR_WHERE")
    if forced in ("app", "tui", "none"):
        return forced
    exe = shutil.which("herdr-where") or os.path.join(HERE, "herdr-where")
    try:
        out = subprocess.run([exe], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return "none"
    return out if out in ("app", "tui") else "none"


def need():
    """The backend, or BackendError when not inside Herdr (never guess)."""
    w = where()
    if w == "none":
        raise BackendError("not inside Herdr (herdr-where says none): no tab/agent access")
    return w


def _tui(*args, check=True, timeout=90):
    """herdr CLI -> its "result" object ({} when absent or not JSON)."""
    out = _run(_cmd("HERDR_CMD", "herdr") + list(args), check=check, timeout=timeout).stdout
    r = _loads(out)
    return r.get("result", {}) if isinstance(r, dict) else {}


def _tui_text(*args, check=False):
    return _run(_cmd("HERDR_CMD", "herdr") + list(args), check=check).stdout


def _hc(*args, check=True, timeout=60):
    return _loads(_run(_cmd("HC_CMD", "hc") + list(args), check=check, timeout=timeout).stdout)


def _hc_text(*args, check=False):
    return _run(_cmd("HC_CMD", "hc") + list(args), check=check).stdout


def _app(command, params=None, check=True):
    argv = _cmd("HERDR_APP_CMD", "herdr-app") + ["do", command]
    if params is not None:
        argv.append(json.dumps(params))
    return _loads(_run(argv, check=check).stdout)


def _app_ls():
    return _loads(_run(_cmd("HERDR_APP_CMD", "herdr-app") + ["ls"], check=False).stdout)


def _best_status(statuses):
    sts = [s for s in statuses if s]
    for want in STATUS_RANK:
        if want in sts:
            return want
    return sts[0] if sts else None


# ---------------------------------------------------------------- listing

def normalize_app(ls, get):
    """(tabs, agents) from a `herdr-app ls` document; get(terminal) -> that terminal's `hc get` dict (for the current
    cwd and session label). Pure: mr_status feeds it fixtures."""
    tabs, agents = [], []
    for sp in ls.get("spaces", []):
        for t in sp.get("tabs", []):
            terms = t.get("terminals", [])
            tabs.append({"tab_id": t["id"], "label": t.get("name") or "",
                         "status": _best_status([x.get("status") for x in terms])})
            for x in terms:
                if not x.get("app"):      # a plain shell: not an agent
                    continue
                g = get(x["terminal"]) or {}
                cwd = (g.get("foreground") or {}).get("cwd") or g.get("cwd") or ""
                agents.append({"ref": x["terminal"], "id": x["terminal"], "name": x.get("name") or x["terminal"],
                               "tab_id": t["id"], "cwd": cwd, "status": x.get("status"), "app": x["app"],
                               "session_id": (g.get("labels") or {}).get(SESSION_LABEL) or None})
    return tabs, agents


def normalize_tui(tab_list, agent_list):
    """(tabs, agents) from the `result` objects of `herdr tab list` / `herdr agent list`."""
    tabs = [{"tab_id": t["tab_id"], "label": t.get("label", ""), "status": t.get("agent_status")}
            for t in (tab_list or {}).get("tabs", [])]
    agents = [{"ref": a.get("name"), "id": a.get("pane_id"), "name": a.get("name"), "tab_id": a.get("tab_id"),
               "cwd": a.get("foreground_cwd") or a.get("cwd") or "", "status": a.get("agent_status"),
               "app": a.get("agent"), "session_id": (a.get("agent_session") or {}).get("value") or None,
               "branch": a.get("branch")} for a in (agent_list or {}).get("agents", [])]
    return tabs, agents


def _app_view():
    return normalize_app(_app_ls(), lambda term: _hc("get", term, "--json", check=False))


def _tui_view():
    return normalize_tui(_tui("tab", "list", check=False), _tui("agent", "list", check=False))


def listing():
    """(tabs, agents) in one pass. ([], []) outside Herdr."""
    w = where()
    return _app_view() if w == "app" else _tui_view() if w == "tui" else ([], [])


def tabs():
    return listing()[0]


def agents():
    return listing()[1]


def my_id():
    """The id that identifies this process's own agent (matches agent['id']); None outside Herdr."""
    w = where()
    return os.environ.get("HC_TERMINAL_ID") if w == "app" else os.environ.get("HERDR_PANE_ID") if w == "tui" else None


# ---------------------------------------------------------------- actions

def focus_tab(tab_id, agent=None):
    """Show a tab (and its agent when known). Failure is not fatal."""
    w = where()
    if w == "tui":
        _run(_cmd("HERDR_CMD", "herdr") + ["tab", "focus", tab_id], check=False)
    elif w == "app":
        if agent:
            _app("agent.focus", {"terminal": agent}, check=False)
        else:
            _app("tab.select", {"id": tab_id}, check=False)


def close_tab(tab_id):
    """Close a tab and end its terminals. The app asks first unless confirmed, and a caller only gets here
    after the user's ok, so it is confirmed."""
    w = need()
    if w == "tui":
        _tui("tab", "close", tab_id)
    else:
        _app("tab.close", {"id": tab_id, "confirmed": True})


def close_command(tab_id):
    """The shell command that closes tab_id on the current backend (for proposed cleanup scripts)."""
    if need() == "tui":
        return "herdr tab close %s" % shlex.quote(tab_id)
    return "herdr-app do tab.close %s" % shlex.quote(json.dumps({"id": tab_id, "confirmed": True}, separators=(",", ":")))


def prompt(ref, text):
    if need() == "tui":
        _tui("agent", "prompt", ref, text)
    else:
        _hc("send", ref, text)


def read_screen(ref, lines=40):
    if need() == "tui":
        return _tui_text("agent", "read", ref, "--lines", str(lines))
    return _hc_text("read", ref, "--lines", str(lines))


# ---------------------------------------------------------------- start an agent in a new tab

def _settle_shell(pane):
    """TUI only: wait for the new tab's shell prompt; answer an oh-my-zsh update prompt with n."""
    last, stable = None, 0
    for _ in range(50):
        txt = _tui_text("pane", "read", pane, "--lines", "10")
        if re.search(r"\[Y/n\]|\(Y/n\)|\[y/N\]|Would you like to (check|update)", txt):
            _tui_text("pane", "send-text", pane, "n")
            _tui_text("pane", "send-keys", pane, "enter")
            last, stable = None, 0
        elif txt.strip() and txt == last:
            stable += 1
            if stable >= 3:
                return
        else:
            stable = 0
        last = txt
        time.sleep(0.4)


def _blocked_msg(label, how):
    return ("agent is blocked at startup (usually Claude's folder-trust dialog). Answer it in tab %r (%s), "
            "then send the first prompt yourself." % (label, how))


def _await_app_ready(term, has_task, timeout):
    """Poll `hc get` until the agent is usable. -> (state, session_id): state is ok | blocked | unsent | exited | slow.
    With a task, hc delivers it with the launch and `first_message` is only set when that FAILED ({sent:false,
    reason}); delivery shows as the agent working (or already done). Without a task, ready means idle."""
    deadline = time.monotonic() + timeout
    sid = None
    while True:
        g = _hc("get", term, "--json", check=False)
        sid = (g.get("labels") or {}).get(SESSION_LABEL) or sid
        st = (g.get("status") or {}).get("state")
        fm = g.get("first_message")
        if g and g.get("state") not in (None, "live"):
            return "exited", sid
        if st == "blocked":
            return "blocked", sid
        if has_task:
            if isinstance(fm, dict) and fm.get("sent") is False and fm.get("reason"):
                return "unsent", sid
            if (isinstance(fm, dict) and fm.get("sent")) or st in ("working", "done"):
                return "ok", sid
        elif st in ("idle", "done"):
            return "ok", sid
        if time.monotonic() > deadline:
            return "slow", sid
        time.sleep(0.5)


def open_claude_tab(cwd, label, name, args, prompt_text=None, focus=False, env=None, timeout=90):
    """New tab named `label` in `cwd` running `claude <args>` (the first prompt goes in with the launch).
    -> {tab, tab_id, agent, session_id[, blocked]}. `name` is the TUI agent name; the app addresses agents by
    terminal, so it ignores it. `env` is a dict exported to the agent (the app has no env option: wrapped in `env`)."""
    w = need()
    env = {k: v for k, v in (env or {}).items() if v}
    if w == "tui":
        taken = {a.get("name") for a in agents()}
        base, n = name, 1
        while name in taken:
            n += 1
            name = "%s-%d" % (base, n)
        envargs = [x for k, v in env.items() for x in ("--env", "%s=%s" % (k, v))]
        tab = _tui("tab", "create", "--cwd", cwd, "--label", label, "--focus" if focus else "--no-focus", *envargs)
        pane, tab_id = tab["root_pane"]["pane_id"], tab["tab"]["tab_id"]
        _settle_shell(pane)
        try:
            res = _tui("agent", "start", name, "--kind", "claude", "--pane", pane, "--timeout", str(timeout * 1000), "--", *args)
        except BackendError as ex:
            if "agent_not_ready" in str(ex) or "blocked" in str(ex):
                return {"tab": label, "tab_id": tab_id, "agent": name, "session_id": None,
                        "blocked": _blocked_msg(label, "herdr tab focus %s" % tab_id)}
            raise
        sid = ((res.get("agent") or {}).get("agent_session") or {}).get("value")
        if prompt_text:
            _tui("agent", "prompt", name, prompt_text)
        return {"tab": label, "tab_id": tab_id, "agent": name, "session_id": sid}
    argv = ["claude", *args]
    if env:
        argv = ["env", *["%s=%s" % kv for kv in env.items()], *argv]
    params = {"name": label, "folder": cwd, "argv": argv, "focus": bool(focus)}
    if prompt_text:
        params["task"] = prompt_text
    res = _app("tab.new", params)
    term, tab_id = res.get("terminal"), res.get("tab")
    if not term or not tab_id:
        raise BackendError("herdr-app tab.new returned no tab/terminal: %r" % (res,))
    state, sid = _await_app_ready(term, bool(prompt_text), timeout)
    out = {"tab": label, "tab_id": tab_id, "agent": term, "session_id": sid}
    if state == "blocked":
        out["blocked"] = _blocked_msg(label, "herdr-app do tab.select '{\"id\":\"%s\"}'" % tab_id)
    elif state == "unsent":
        out["blocked"] = "the first prompt was not delivered: read the screen with `hc read %s`, resolve it, then send it yourself" % term
    elif state == "exited":
        raise BackendError("the agent in tab %r exited at startup: `hc read %s` shows why" % (label, term))
    elif state == "slow":
        out["warning"] = "agent not confirmed ready after %ds: check `hc read %s`" % (timeout, term)
    return out
