#!/usr/bin/env python3
"""Tests for herdr_backend.py and herdr-where against FAKE herdr / hc / herdr-app binaries.
Nothing here talks to a real Herdr; every call the code makes is logged to a file and asserted.

  python3 -I ~/.claude/scripts/test_herdr_backend.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import herdr_backend as hb  # noqa: E402

# One fake for all three tools: `python3 fake.py <tool> <args…>`. WORLD (json file) maps
# "<tool>|<args joined by space>" (longest matching prefix wins) to {"out": <json or str>, "rc": n}.
FAKE = r'''
import json, os, sys
tool, args = sys.argv[1], sys.argv[2:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps([tool] + args) + "\n")
world = json.load(open(os.environ["FAKE_WORLD"]))
key = tool + "|" + " ".join(args)
hits = [k for k in world if key.startswith(k)]
if not hits:
    sys.exit(0)
e = world[max(hits, key=len)]
out = e["out"]
sys.stdout.write(out if isinstance(out, str) else json.dumps(out))
sys.exit(e.get("rc", 0))
'''

TUI_TABS = {"result": {"tabs": [
    {"tab_id": "w3:t99", "label": "runner#39953", "agent_status": "idle", "focused": True},
    {"tab_id": "w3:t9P", "label": "runner!7960 · Honour separate protected caches", "agent_status": "working"}]}}
TUI_AGENTS = {"result": {"agents": [
    {"name": "fix39953", "pane_id": "w3:p9V", "tab_id": "w3:t99", "agent": "claude", "agent_status": "idle",
     "cwd": "/launch", "foreground_cwd": "/wt/fix-39953",
     "agent_session": {"kind": "id", "value": "a099be64"}},
    {"name": "runner7960", "pane_id": "w3:pA8", "tab_id": "w3:t9P", "agent": "claude", "agent_status": "working",
     "cwd": "/wt/7960"}]}}
APP_LS = {"spaces": [{"id": "sp1", "name": "~", "tabs": [
    {"id": "tbA", "name": "runner!7960 · Honour separate protected caches", "terminals": [
        {"terminal": "t6z", "status": "done", "app": "claude-code", "name": None}]},
    {"id": "tbB", "name": "11", "terminals": [{"terminal": "t5z", "status": None, "app": None, "name": None}]},
    {"id": "tbC", "name": "review runner!8101", "terminals": [
        {"terminal": "t5y", "status": "working", "app": "claude-code", "name": None}]}]}]}
HC_GET_T6Z = {"address": "t6z", "cwd": "/launch/wt", "foreground": {"cwd": "/wt/7960", "name": "2.1.337"},
              "state": "live", "status": {"app": "claude-code", "state": "done"},
              "labels": {"claude.session": "959c32cd", "where": "~ / runner!7960"}}
HC_GET_T5Y = {"address": "t5y", "cwd": "/repo", "state": "live", "status": {"app": "claude-code", "state": "working"},
              "labels": {}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hbtest-")
        self.log = os.path.join(self.tmp, "log")
        self.world_path = os.path.join(self.tmp, "world.json")
        self.fake = os.path.join(self.tmp, "fake.py")
        with open(self.fake, "w") as f:
            f.write(FAKE)
        self._env = dict(os.environ)
        os.environ.update({
            "FAKE_LOG": self.log, "FAKE_WORLD": self.world_path,
            "HERDR_CMD": "%s %s tui" % (sys.executable, self.fake),
            "HC_CMD": "%s %s hc" % (sys.executable, self.fake),
            "HERDR_APP_CMD": "%s %s app" % (sys.executable, self.fake)})

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)

    def world(self, **w):
        with open(self.world_path, "w") as f:
            json.dump(w, f)

    def calls(self):
        try:
            with open(self.log) as f:
                return [json.loads(l) for l in f]
        except OSError:
            return []

    def backend(self, w):
        os.environ["HERDR_WHERE"] = w


class TestListing(Base):
    def test_tui_normalised(self):
        self.backend("tui")
        self.world(**{"tui|tab list": {"out": TUI_TABS}, "tui|agent list": {"out": TUI_AGENTS}})
        t = hb.tabs()
        self.assertEqual(t[0], {"tab_id": "w3:t99", "label": "runner#39953", "status": "idle"})
        a = {x["name"]: x for x in hb.agents()}
        self.assertEqual(a["fix39953"]["cwd"], "/wt/fix-39953")          # foreground cwd wins
        self.assertEqual(a["fix39953"]["session_id"], "a099be64")
        self.assertEqual(a["fix39953"]["id"], "w3:p9V")
        self.assertEqual(a["fix39953"]["ref"], "fix39953")
        self.assertEqual(a["runner7960"]["cwd"], "/wt/7960")             # falls back to cwd
        self.assertIsNone(a["runner7960"]["session_id"])

    def test_app_normalised(self):
        self.backend("app")
        self.world(**{"app|ls": {"out": APP_LS}, "hc|get t6z": {"out": HC_GET_T6Z}, "hc|get t5y": {"out": HC_GET_T5Y}})
        t = {x["tab_id"]: x for x in hb.tabs()}
        self.assertEqual(t["tbA"]["label"], "runner!7960 · Honour separate protected caches")
        self.assertEqual(t["tbA"]["status"], "done")
        self.assertIsNone(t["tbB"]["status"])
        a = {x["ref"]: x for x in hb.agents()}
        self.assertEqual(set(a), {"t6z", "t5y"})                          # the plain shell t5z is not an agent
        self.assertEqual(a["t6z"]["cwd"], "/wt/7960")                    # CURRENT folder, not the launch folder
        self.assertEqual(a["t6z"]["session_id"], "959c32cd")
        self.assertEqual(a["t6z"]["tab_id"], "tbA")
        self.assertEqual(a["t5y"]["cwd"], "/repo")
        self.assertIsNone(a["t5y"]["session_id"])
        self.assertNotIn(["hc", "get", "t5z", "--json"], self.calls())    # no per-shell lookups

    def test_none_lists_nothing_and_need_raises(self):
        self.backend("none")
        self.world()
        self.assertEqual((hb.tabs(), hb.agents()), ([], []))
        with self.assertRaises(hb.BackendError):
            hb.need()
        self.assertEqual(self.calls(), [])

    def test_my_id(self):
        os.environ.update({"HC_TERMINAL_ID": "t7r", "HERDR_PANE_ID": "w3:p9V"})
        self.backend("app")
        self.assertEqual(hb.my_id(), "t7r")
        self.backend("tui")
        self.assertEqual(hb.my_id(), "w3:p9V")
        self.backend("none")
        self.assertIsNone(hb.my_id())


class TestActions(Base):
    def test_focus(self):
        self.world()
        self.backend("tui")
        hb.focus_tab("w3:t9P", "runner7960")
        self.backend("app")
        hb.focus_tab("tbA", "t6z")
        hb.focus_tab("tbA")
        self.assertEqual(self.calls(), [
            ["tui", "tab", "focus", "w3:t9P"],
            ["app", "do", "agent.focus", '{"terminal": "t6z"}'],
            ["app", "do", "tab.select", '{"id": "tbA"}']])

    def test_close(self):
        self.world()
        self.backend("tui")
        hb.close_tab("w3:t1")
        self.backend("app")
        hb.close_tab("tbA")
        self.assertEqual(self.calls(), [["tui", "tab", "close", "w3:t1"],
                                        ["app", "do", "tab.close", '{"id": "tbA", "confirmed": true}']])
        self.backend("tui")
        self.assertEqual(hb.close_command("w3:t1"), "herdr tab close w3:t1")
        self.backend("app")
        self.assertEqual(hb.close_command("tbA"), """herdr-app do tab.close '{"id":"tbA","confirmed":true}'""")
        self.backend("none")
        with self.assertRaises(hb.BackendError):
            hb.close_tab("x")

    def test_prompt_and_read(self):
        self.world(**{"tui|agent read": {"out": "tui screen"}, "hc|read": {"out": "app screen"}})
        self.backend("tui")
        hb.prompt("fix39953", "hello")
        self.assertEqual(hb.read_screen("fix39953", 5), "tui screen")
        self.backend("app")
        hb.prompt("t6z", "hello")
        self.assertEqual(hb.read_screen("t6z", 5), "app screen")
        self.assertEqual(self.calls(), [["tui", "agent", "prompt", "fix39953", "hello"],
                                        ["tui", "agent", "read", "fix39953", "--lines", "5"],
                                        ["hc", "send", "t6z", "hello"],
                                        ["hc", "read", "t6z", "--lines", "5"]])


class TestOpen(Base):
    def test_app_open_ok(self):
        self.backend("app")
        # real hc: a delivered launch task leaves first_message unset and the agent working/done
        self.world(**{"app|do tab.new": {"out": {"space": "sp1", "tab": "tbN", "terminal": "t9"}},
                      "hc|get t9": {"out": {**HC_GET_T6Z, "status": {"state": "working"}}}})
        r = hb.open_claude_tab("/wt", "runner!1 · title", "mr1", ["--permission-mode", "auto", "--resume", "abc"],
                               "go", focus=False, env={"NOTES_ROOT": "/n", "NOTES_INDEX": ""}, timeout=5)
        self.assertEqual(r, {"tab": "runner!1 · title", "tab_id": "tbN", "agent": "t9", "session_id": "959c32cd"})
        params = json.loads(self.calls()[0][3])
        self.assertEqual(params, {"name": "runner!1 · title", "folder": "/wt", "focus": False, "task": "go",
                                  "argv": ["env", "NOTES_ROOT=/n", "claude", "--permission-mode", "auto", "--resume", "abc"]})

    def test_app_open_ok_when_first_message_says_sent(self):
        self.backend("app")
        self.world(**{"app|do tab.new": {"out": {"tab": "tbN", "terminal": "t9"}},
                      "hc|get t9": {"out": {**HC_GET_T5Y, "status": {"state": "idle"}, "first_message": {"sent": True}}}})
        r = hb.open_claude_tab("/wt", "lbl", "mr1", [], "go", timeout=5)
        self.assertNotIn("blocked", r)
        self.assertNotIn("warning", r)

    def test_app_open_slow_is_a_warning_not_a_blocker(self):
        self.backend("app")
        self.world(**{"app|do tab.new": {"out": {"tab": "tbN", "terminal": "t9"}},
                      "hc|get t9": {"out": {**HC_GET_T5Y, "status": {"state": "idle"}}}})   # task not yet working
        r = hb.open_claude_tab("/wt", "lbl", "mr1", [], "go", timeout=1)
        self.assertIn("not confirmed ready", r["warning"])
        self.assertNotIn("blocked", r)

    def test_app_open_without_task_waits_for_idle_and_has_no_env_wrapper(self):
        self.backend("app")
        idle = {**HC_GET_T5Y, "status": {"state": "idle"}}
        self.world(**{"app|do tab.new": {"out": {"tab": "tbN", "terminal": "t9"}}, "hc|get t9": {"out": idle}})
        r = hb.open_claude_tab("/wt", "x", "mr1", ["--permission-mode", "auto"], None, focus=True, timeout=5)
        self.assertNotIn("blocked", r)
        params = json.loads(self.calls()[0][3])
        self.assertEqual(params["argv"], ["claude", "--permission-mode", "auto"])
        self.assertNotIn("task", params)
        self.assertTrue(params["focus"])

    def test_app_open_blocked_is_reported_not_answered(self):
        self.backend("app")
        blocked = {**HC_GET_T5Y, "status": {"state": "blocked"}, "first_message": {"sent": False}}
        self.world(**{"app|do tab.new": {"out": {"tab": "tbN", "terminal": "t9"}}, "hc|get t9": {"out": blocked}})
        r = hb.open_claude_tab("/wt", "lbl", "mr1", [], "go", timeout=5)
        self.assertIn("folder-trust", r["blocked"])
        self.assertEqual(r["tab_id"], "tbN")
        self.assertFalse([c for c in self.calls() if c[:2] == ["hc", "keys"] or c[:2] == ["hc", "send"]])

    def test_app_open_unsent_first_message(self):
        self.backend("app")
        unsent = {**HC_GET_T5Y, "first_message": {"sent": False, "reason": "startup timed out"}}
        self.world(**{"app|do tab.new": {"out": {"tab": "tbN", "terminal": "t9"}}, "hc|get t9": {"out": unsent}})
        r = hb.open_claude_tab("/wt", "lbl", "mr1", [], "go", timeout=5)
        self.assertIn("not delivered", r["blocked"])

    def test_app_open_exited(self):
        self.backend("app")
        self.world(**{"app|do tab.new": {"out": {"tab": "tbN", "terminal": "t9"}},
                      "hc|get t9": {"out": {"state": "finished"}}})
        with self.assertRaises(hb.BackendError):
            hb.open_claude_tab("/wt", "lbl", "mr1", [], "go", timeout=5)

    def test_tui_open(self):
        self.backend("tui")
        self.world(**{"tui|agent list": {"out": {"result": {"agents": [{"name": "mr1"}]}}},
                      "tui|tab create": {"out": {"result": {"root_pane": {"pane_id": "w1:p1"}, "tab": {"tab_id": "w1:t1"}}}},
                      "tui|pane read": {"out": "user@host % "},
                      "tui|agent start": {"out": {"result": {"agent": {"agent_session": {"value": "sid-1"}}}}}})
        r = hb.open_claude_tab("/wt", "lbl", "mr1", ["--permission-mode", "auto"], "go", focus=False,
                               env={"NOTES_ROOT": "/n"}, timeout=90)
        self.assertEqual(r, {"tab": "lbl", "tab_id": "w1:t1", "agent": "mr1-2", "session_id": "sid-1"})  # mr1 was taken
        c = self.calls()
        self.assertIn(["tui", "tab", "create", "--cwd", "/wt", "--label", "lbl", "--no-focus", "--env", "NOTES_ROOT=/n"], c)
        self.assertIn(["tui", "agent", "start", "mr1-2", "--kind", "claude", "--pane", "w1:p1", "--timeout", "90000",
                       "--", "--permission-mode", "auto"], c)
        self.assertEqual(c[-1], ["tui", "agent", "prompt", "mr1-2", "go"])

    def test_tui_open_blocked(self):
        self.backend("tui")
        self.world(**{"tui|agent list": {"out": {"result": {"agents": []}}},
                      "tui|tab create": {"out": {"result": {"root_pane": {"pane_id": "w1:p1"}, "tab": {"tab_id": "w1:t1"}}}},
                      "tui|pane read": {"out": "user@host % "},
                      "tui|agent start": {"out": "agent_not_ready", "rc": 1}})
        r = hb.open_claude_tab("/wt", "lbl", "mr1", [], "go", timeout=90)
        self.assertIn("folder-trust", r["blocked"])
        self.assertNotIn(["tui", "agent", "prompt", "mr1", "go"], self.calls())

    def test_none_refuses(self):
        self.backend("none")
        self.world()
        with self.assertRaises(hb.BackendError):
            hb.open_claude_tab("/wt", "lbl", "mr1", [], "go")
        self.assertEqual(self.calls(), [])


class TestHerdrWhere(unittest.TestCase):
    """The real herdr-where script, with fake `hc` / `herdr` binaries first on PATH."""

    def run_where(self, env, hc_ok=True, herdr_ok=True):
        tmp = tempfile.mkdtemp(prefix="hwtest-")
        for name, ok in (("hc", hc_ok), ("herdr", herdr_ok)):
            p = os.path.join(tmp, name)
            with open(p, "w") as f:
                f.write("#!/bin/sh\nexit %d\n" % (0 if ok else 1))
            os.chmod(p, 0o755)
        base = {"PATH": tmp + ":/usr/bin:/bin", "HOME": tmp}
        out = subprocess.run([os.path.join(HERE, "herdr-where")] + (["--json"] if env.pop("JSON", None) else []),
                             env={**base, **env}, capture_output=True, text=True)
        return out.stdout.strip()

    def test_app(self):
        self.assertEqual(self.run_where({"HC_TERMINAL_ID": "t7"}), "app")

    def test_app_wins_over_leaked_tui_vars(self):
        self.assertEqual(self.run_where({"HC_TERMINAL_ID": "t7", "HERDR_ENV": "1", "HERDR_PANE_ID": "w1:p1"}), "app")

    def test_tui(self):
        self.assertEqual(self.run_where({"HERDR_ENV": "1", "HERDR_PANE_ID": "w1:p1"}), "tui")

    def test_none(self):
        self.assertEqual(self.run_where({}), "none")

    def test_dead_lookup_is_none(self):
        self.assertEqual(self.run_where({"HC_TERMINAL_ID": "t7"}, hc_ok=False), "none")
        self.assertEqual(self.run_where({"HERDR_ENV": "1", "HERDR_PANE_ID": "w1:p1"}, herdr_ok=False), "none")

    def test_json(self):
        self.assertEqual(json.loads(self.run_where({"HC_TERMINAL_ID": "t7", "JSON": "1"})), {"where": "app", "id": "t7"})


if __name__ == "__main__":
    unittest.main()
