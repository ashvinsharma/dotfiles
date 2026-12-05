#!/usr/bin/env python3
"""mr_status's Herdr tab column on both front ends: fixtures (never a live Herdr) and fake binaries.

  python3 -I ~/.claude/skills/mr-status/scripts/test_mr_status_herdr.py
"""
import importlib.util
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "..", "..", "scripts"))
sys.path.insert(0, SCRIPTS)
from test_herdr_backend import FAKE  # noqa: E402

spec = importlib.util.spec_from_file_location("mr_status", os.path.join(HERE, "mr_status.py"))
ms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ms)

PROJECT = "gitlab-org/gitlab-runner"
URL = "https://gitlab.com/gitlab-org/gitlab-runner/-/merge_requests/7960"

TUI_TABS = {"result": {"tabs": [
    {"tab_id": "w3:t9P", "label": "runner!7960"},
    {"tab_id": "w3:t99", "label": "runner#39953"},
    {"tab_id": "w3:t9Y", "label": "review runner!8101"}]}}
TUI_AGENTS = {"result": {"agents": [
    {"name": "runner7960", "tab_id": "w3:t9P", "cwd": "/w/gitlab-runner/.claude/worktrees/x", "branch": "fix-7960"},
    {"name": "fix39953", "tab_id": "w3:t99", "cwd": "/w/gitlab-runner-worktrees/fix-39953", "branch": "fix-39953"}]}}
APP_LS = {"spaces": [{"id": "sp", "name": "~", "tabs": [
    {"id": "tbA", "name": "runner!7960 · Honour separate protected caches",
     "terminals": [{"terminal": "t6z", "status": "done", "app": "claude-code", "name": None}]},
    {"id": "tbB", "name": "review runner!8101 · Update dependency rumdl",
     "terminals": [{"terminal": "t5y", "status": "done", "app": "claude-code", "name": None}]},
    {"id": "tbC", "name": "11", "terminals": [{"terminal": "t5z", "status": None, "app": None, "name": None}]}]}]}


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="mrs-")

    def put(self, name, data):
        with open(os.path.join(self.dir, name), "w") as f:
            json.dump(data, f)

    def tabs(self, **kw):
        return ms.Tabs(ms.Source(self.dir), index_path=kw.get("index_path"))

    def test_tui_fixtures_match_by_branch_then_label(self):
        self.put("herdr-tab-list.json", TUI_TABS)
        self.put("herdr-agent-list.json", TUI_AGENTS)
        t = self.tabs()
        self.assertEqual(t.find(PROJECT, 7960, "fix-7960", URL), "runner!7960")       # (1) agent on the MR's branch
        self.assertEqual(t.find(PROJECT, 8101, "other", URL.replace("7960", "8101")), None)   # no agent, label is a different tab
        self.assertEqual(t.find(PROJECT, 1, "nope", URL), None)

    def test_app_fixtures_match_new_style_labels(self):
        self.put("herdr-app-ls.json", APP_LS)
        self.put("hc-get-t6z.json", {"cwd": "/launch", "foreground": {"cwd": "/w/gitlab-runner/.claude/worktrees/x"}})
        self.put("hc-get-t5y.json", {"cwd": "/w/gitlab-runner"})
        t = self.tabs()
        self.assertEqual(t.find(PROJECT, 7960, "", URL), "runner!7960 · Honour separate protected caches")
        self.assertEqual(t.find(PROJECT, 8101, "", URL), "review runner!8101 · Update dependency rumdl")
        self.assertIsNone(t.find(PROJECT, 796, "", URL))          # !796 is not a prefix of !7960
        self.assertIsNone(t.find("gitlab-org/other-project", 7960, "", URL))   # project prefix must match

    def test_app_fixtures_fall_back_to_the_notes_index(self):
        self.put("herdr-app-ls.json", APP_LS)
        idx = os.path.join(self.dir, "idx.json")
        with open(idx, "w") as f:
            json.dump({"entries": [{"ref": f"{PROJECT}!9999", "tab": "runner!9999 · from the index"}]}, f)
        t = self.tabs(index_path=idx)
        self.assertEqual(t.find(PROJECT, 9999, "", ""), "runner!9999 · from the index")

    def test_app_shell_terminals_are_not_agents(self):
        self.put("herdr-app-ls.json", APP_LS)
        tabs, agents = ms.Source(self.dir).herdr_view()
        self.assertEqual({a["ref"] for a in agents}, {"t6z", "t5y"})
        self.assertEqual(len(tabs), 3)

    def test_no_fixture_files_means_empty_not_a_live_lookup(self):
        os.environ["HERDR_WHERE"] = "app"
        os.environ["HC_CMD"] = os.environ["HERDR_APP_CMD"] = os.environ["HERDR_CMD"] = "/nonexistent/would-fail-loudly"
        try:
            src = ms.Source(self.dir)
            self.assertEqual(src.herdr_view(), ([], []))
            self.assertEqual(src.warnings, [])
        finally:
            for k in ("HERDR_WHERE", "HC_CMD", "HERDR_APP_CMD", "HERDR_CMD"):
                os.environ.pop(k, None)

    def test_disabled_herdr_reads_nothing(self):
        self.put("herdr-app-ls.json", APP_LS)
        t = ms.Tabs(ms.Source(self.dir), enabled=False, index_path=None)
        self.assertEqual(t.agents, [])


class Live(unittest.TestCase):
    """The live (non-fixture) path with fake binaries and the HERDR_WHERE seam."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mrs-live-")
        fake = os.path.join(self.tmp, "fake.py")
        with open(fake, "w") as f:
            f.write(FAKE)
        self.world_path, self.log = os.path.join(self.tmp, "world.json"), os.path.join(self.tmp, "log")
        py = "%s %s" % (sys.executable, fake)
        self._env = dict(os.environ)
        os.environ.update({"FAKE_LOG": self.log, "FAKE_WORLD": self.world_path, "HERDR_CMD": py + " tui",
                           "HC_CMD": py + " hc", "HERDR_APP_CMD": py + " app"})

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)

    def world(self, **w):
        with open(self.world_path, "w") as f:
            json.dump(w, f)

    def test_app_live(self):
        os.environ["HERDR_WHERE"] = "app"
        self.world(**{"app|ls": {"out": APP_LS},
                      "hc|get t6z": {"out": {"foreground": {"cwd": "/w/gitlab-runner/.claude/worktrees/x"}}},
                      "hc|get t5y": {"out": {"cwd": "/w/gitlab-runner"}}})
        src = ms.Source()
        t = ms.Tabs(src, index_path=None)
        self.assertEqual(t.find(PROJECT, 7960, "", URL), "runner!7960 · Honour separate protected caches")
        self.assertEqual(src.warnings, [])

    def test_tui_live(self):
        os.environ["HERDR_WHERE"] = "tui"
        self.world(**{"tui|tab list": {"out": TUI_TABS}, "tui|agent list": {"out": TUI_AGENTS}})
        t = ms.Tabs(ms.Source(), index_path=None)
        self.assertEqual(t.find(PROJECT, 7960, "fix-7960", URL), "runner!7960")

    def test_outside_herdr_warns_and_leaves_the_column_empty(self):
        os.environ["HERDR_WHERE"] = "none"
        self.world()
        src = ms.Source()
        t = ms.Tabs(src, index_path=None)
        self.assertEqual(t.agents, [])
        self.assertTrue(any("not inside Herdr" in w for w in src.warnings), src.warnings)
        self.assertFalse(os.path.exists(self.log))          # nothing was called

    def test_failed_lookup_is_a_warning_not_a_crash(self):
        os.environ["HERDR_WHERE"] = "tui"
        os.environ["HERDR_CMD"] = "/nonexistent/herdr"
        src = ms.Source()
        self.assertEqual(src.herdr_view(), ([], []))
        self.assertTrue(any(w.startswith("herdr:") for w in src.warnings), src.warnings)


if __name__ == "__main__":
    unittest.main()
