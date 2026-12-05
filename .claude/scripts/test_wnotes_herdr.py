#!/usr/bin/env python3
"""wnotes against FAKE Herdr binaries, in a scratch repo + scratch notes root (HOME is a temp dir; the real
notes index, worktrees and tabs are never touched). Covers start / resume / briefing / stamp on both front ends.

  python3 -I ~/.claude/scripts/test_wnotes_herdr.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_herdr_backend import FAKE  # noqa: E402  (the generic fake herdr / hc / herdr-app)

WNOTES = os.environ.get("WNOTES_UNDER_TEST") or os.path.join(HERE, "wnotes")   # override: mutation checks
URL = "https://gitlab.com/grp/proj/-/merge_requests/5"
REF = "grp/proj!5"
META = {"title": "Make it work", "state": "opened", "web_url": URL, "source_branch": "feat", "description": "d"}


def sh(*argv, cwd=None):
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=True).stdout


class Base(unittest.TestCase):
    def setUp(self):
        t = self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="wntest-"))
        self.notes, self.log = os.path.join(t, "notes"), os.path.join(t, "log")
        self.index = os.path.join(self.notes, "notes-index.json")
        self.repo, self.wtdir = os.path.join(t, "repo"), os.path.join(t, "wt")
        os.makedirs(self.repo)
        sh("git", "init", "-q", "-b", "main", self.repo)
        sh("git", "-C", self.repo, "-c", "user.email=a@b", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "i")
        sh("git", "-C", self.repo, "branch", "feat")
        sh("git", "-C", self.repo, "remote", "add", "origin", "https://gitlab.com/grp/proj.git")
        self.meta = os.path.join(t, "meta.json")
        with open(self.meta, "w") as f:
            json.dump(META, f)
        self.fake = os.path.join(t, "fake.py")
        with open(self.fake, "w") as f:
            f.write(FAKE)
        self.world_path = os.path.join(t, "world.json")
        bin_ = os.path.join(t, "bin")
        os.makedirs(bin_)
        with open(os.path.join(bin_, "glab"), "w") as f:      # no network, ever: every glab call fails
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(bin_, "glab"), 0o755)
        self.tabname = os.path.join(t, "tab-name")
        with open(self.tabname, "w") as f:
            f.write("#!/bin/sh\necho 'proj!5 · Make it work'\n")
        os.chmod(self.tabname, 0o755)
        py = "%s %s" % (sys.executable, self.fake)
        self.env = {"PATH": bin_ + ":" + os.environ["PATH"], "HOME": t, "NOTES_ROOT": self.notes,
                    "NOTES_INDEX": self.index, "FAKE_LOG": self.log, "FAKE_WORLD": self.world_path,
                    "HERDR_CMD": py + " tui", "HC_CMD": py + " hc", "HERDR_APP_CMD": py + " app",
                    "WNOTES_TAB_NAME": self.tabname}
        self.world()

    def world(self, **w):
        with open(self.world_path, "w") as f:
            json.dump(w, f)

    def calls(self):
        try:
            with open(self.log) as f:
                return [json.loads(l) for l in f]
        except OSError:
            return []

    def wn(self, *args, backend="app", env=None, expect=0):
        e = dict(self.env, HERDR_WHERE=backend, **(env or {}))
        p = subprocess.run([sys.executable, "-I", WNOTES, *args], env=e, capture_output=True, text=True)
        self.assertEqual(p.returncode, expect, "rc=%s\nstdout:\n%s\nstderr:\n%s" % (p.returncode, p.stdout, p.stderr))
        return p.stdout + p.stderr

    def start(self, *extra, backend="app", expect=0):
        return self.wn("start", URL, "--meta", self.meta, "--repo-dir", self.repo, "--worktree-dir", self.wtdir,
                       "--no-fetch", *extra, backend=backend, expect=expect)

    def entry(self):
        with open(self.index) as f:
            return next(e for e in json.load(f)["entries"] if e["ref"] == REF)

    @property
    def wt(self):
        return os.path.join(self.wtdir, "feat")


def app_world(tabs=(), gets=None, new=("tbNew", "t9"), **extra):
    """herdr-app ls with the given [(tab_id, label, terminal, status, app)], plus hc get answers."""
    ls = {"spaces": [{"id": "sp", "name": "~", "tabs": [
        {"id": tid, "name": label, "terminals": [{"terminal": term, "status": st, "app": app, "name": None}]}
        for tid, label, term, st, app in tabs]}]}
    w = {"app|ls": {"out": ls}, "app|do tab.new": {"out": {"space": "sp", "tab": new[0], "terminal": new[1]}}}
    for k, v in (gets or {}).items():
        w["hc|get " + k + " "] = {"out": v}
    w.update(extra)
    return w


IDLE_NO_SESSION = {"state": "live", "status": {"state": "idle"}, "labels": {}}


class TestStart(Base):
    def test_app_opens_tab_named_from_tab_name_in_the_worktree(self):
        self.world(**app_world(gets={"t9": {**IDLE_NO_SESSION, "labels": {"claude.session": "sid-new"}}}))
        out = self.start()
        self.assertIn("STARTED " + REF, out)
        new = [c for c in self.calls() if c[:3] == ["app", "do", "tab.new"]]
        self.assertEqual(len(new), 1)
        p = json.loads(new[0][3])
        self.assertEqual(p["name"], "proj!5 · Make it work")
        self.assertEqual(p["folder"], self.wt)
        self.assertEqual(p["argv"], ["env", "NOTES_ROOT=" + self.notes, "NOTES_INDEX=" + self.index,
                                     "claude", "--permission-mode", "auto"])
        self.assertFalse(p["focus"])
        self.assertNotIn("task", p)
        e = self.entry()
        self.assertEqual((e["tab"], e["session_id"], e["session_cwd"]), ("proj!5 · Make it work", "sid-new", self.wt))

    def test_label_flag_wins_over_tab_name(self):
        self.world(**app_world(gets={"t9": IDLE_NO_SESSION}))
        self.start("--label", "mine")
        p = json.loads([c for c in self.calls() if c[:3] == ["app", "do", "tab.new"]][0][3])
        self.assertEqual(p["name"], "mine")
        self.assertEqual(self.entry()["tab"], "mine")

    def test_missing_tab_name_helper_falls_back_to_short_label(self):
        self.world(**app_world(gets={"t9": IDLE_NO_SESSION}))
        self.env["WNOTES_TAB_NAME"] = os.path.join(self.tmp, "nope")
        self.start()
        p = json.loads([c for c in self.calls() if c[:3] == ["app", "do", "tab.new"]][0][3])
        self.assertEqual(p["name"], "proj!5")

    def test_failing_tab_name_helper_falls_back(self):
        with open(self.tabname, "w") as f:
            f.write("#!/bin/sh\necho partial; exit 1\n")
        self.world(**app_world(gets={"t9": IDLE_NO_SESSION}))
        self.start()
        self.assertEqual(self.entry()["tab"], "proj!5")

    def test_prompt_goes_in_with_the_launch(self):
        self.world(**app_world(gets={"t9": {**IDLE_NO_SESSION, "status": {"state": "working"}}}))   # real hc: no first_message
        self.start("--prompt", "go on", "--focus")
        p = json.loads([c for c in self.calls() if c[:3] == ["app", "do", "tab.new"]][0][3])
        self.assertEqual((p["task"], p["focus"]), ("go on", True))

    def test_app_blocked_trust_dialog_is_reported_not_answered(self):
        self.world(**app_world(gets={"t9": {"state": "live", "status": {"state": "blocked"}, "labels": {}}}))
        out = self.start()
        self.assertIn("folder-trust", out)
        self.assertFalse([c for c in self.calls() if c[:2] in (["hc", "send"], ["hc", "keys"])])

    def test_existing_tab_is_reused_not_duplicated(self):
        os.makedirs(self.wtdir, exist_ok=True)
        self.start("--no-agent")      # creates the worktree + note + index first
        self.world(**app_world(tabs=[("tbOld", "proj!5 · Make it work", "t3", "idle", "claude-code")],
                               gets={"t3": {"state": "live", "status": {"state": "idle"}, "cwd": self.wt,
                                            "foreground": {"cwd": self.wt}, "labels": {"claude.session": "sid-old"}}}))
        out = self.start("--focus")
        self.assertIn("tab already existed", out)
        self.assertFalse([c for c in self.calls() if c[:3] == ["app", "do", "tab.new"]])
        self.assertIn(["app", "do", "agent.focus", '{"terminal": "t3"}'], self.calls())
        self.assertEqual(self.entry()["session_id"], "sid-old")

    def test_no_agent_never_touches_herdr_or_tab_name(self):
        out = self.start("--no-agent", backend="none")
        self.assertIn("skip: --no-agent", out)
        self.assertEqual(self.calls(), [])
        self.assertTrue(os.path.isdir(self.wt))

    def test_none_backend_finishes_the_rest_then_exits_3(self):
        out = self.start(backend="none", expect=3)
        self.assertIn("not inside Herdr", out)
        self.assertEqual(self.calls(), [])
        self.assertTrue(os.path.isdir(self.wt))
        self.assertNotIn("tab", self.entry())          # nothing pretends a tab exists

    def test_tui_start(self):
        self.world(**{"tui|tab list": {"out": {"result": {"tabs": []}}},
                      "tui|agent list": {"out": {"result": {"agents": []}}},
                      "tui|tab create": {"out": {"result": {"root_pane": {"pane_id": "w1:p1"}, "tab": {"tab_id": "w1:t1"}}}},
                      "tui|pane read": {"out": "user@host % "},
                      "tui|agent start": {"out": {"result": {"agent": {"agent_session": {"value": "sid-tui"}}}}}})
        self.start(backend="tui")
        c = self.calls()
        self.assertIn(["tui", "tab", "create", "--cwd", self.wt, "--label", "proj!5 · Make it work", "--no-focus",
                       "--env", "NOTES_ROOT=" + self.notes, "--env", "NOTES_INDEX=" + self.index], c)
        self.assertIn(["tui", "agent", "start", "mr5", "--kind", "claude", "--pane", "w1:p1", "--timeout", "90000",
                       "--", "--permission-mode", "auto"], c)
        self.assertEqual(self.entry()["session_id"], "sid-tui")
        self.assertFalse([x for x in c if x[0] in ("app", "hc")])


class TestResume(Base):
    def setUp(self):
        super().setUp()
        self.start("--no-agent", backend="none")
        self.wn("add", "--ref", REF, "--tab", "proj!5 · Make it work", "--session", "sid-idx", backend="none")
        self.wn("add", "--ref", REF, "--url", URL, backend="none")
        e = self.entry()
        # the index only trusts session_id when session_cwd is the worktree
        with open(self.index) as f:
            idx = json.load(f)
        idx["entries"][0]["session_cwd"] = self.wt
        with open(self.index, "w") as f:
            json.dump(idx, f)
        self.assertEqual(e["worktree"], self.wt)

    def live_tab_world(self, status="idle"):
        return app_world(tabs=[("tbOld", "proj!5 · Make it work", "t3", status, "claude-code")],
                         gets={"t3": {"state": "live", "status": {"state": status}, "cwd": self.wt,
                                      "foreground": {"cwd": self.wt}, "labels": {}}})

    def test_app_live_tab_is_focused_and_prompted_when_idle(self):
        self.world(**self.live_tab_world("idle"))
        out = self.wn("resume", REF, "--prompt", "continue")
        self.assertIn("TAB EXISTS", out)
        c = self.calls()
        self.assertIn(["app", "do", "agent.focus", '{"terminal": "t3"}'], c)
        self.assertIn(["hc", "send", "t3", "continue"], c)
        self.assertFalse([x for x in c if x[:3] == ["app", "do", "tab.new"]])

    def test_app_busy_agent_is_focused_but_not_prompted(self):
        self.world(**self.live_tab_world("working"))
        out = self.wn("resume", REF, "--prompt", "continue")
        self.assertIn("not prompting", out)
        self.assertFalse([x for x in self.calls() if x[:2] == ["hc", "send"]])

    def test_app_recreates_the_tab_with_claude_resume(self):
        self.world(**app_world(gets={"t9": IDLE_NO_SESSION}))
        out = self.wn("resume", REF)
        self.assertIn("claude --resume sid-idx (index)", out)
        p = json.loads([c for c in self.calls() if c[:3] == ["app", "do", "tab.new"]][0][3])
        self.assertEqual(p["argv"][-4:], ["--permission-mode", "auto", "--resume", "sid-idx"])
        self.assertEqual((p["name"], p["folder"]), ("proj!5 · Make it work", self.wt))
        self.assertNotIn("task", p)               # resuming: the session already has its context

    def test_resume_label_flag_wins(self):
        self.world(**app_world(gets={"t9": IDLE_NO_SESSION}))
        self.wn("resume", REF, "--label", "custom")
        p = json.loads([c for c in self.calls() if c[:3] == ["app", "do", "tab.new"]][0][3])
        self.assertEqual(p["name"], "custom")

    def test_tui_live_tab(self):
        self.world(**{"tui|tab list": {"out": {"result": {"tabs": [
                          {"tab_id": "w1:t1", "label": "proj!5 · Make it work", "agent_status": "idle"}]}}},
                      "tui|agent list": {"out": {"result": {"agents": [
                          {"name": "mr5", "pane_id": "w1:p1", "tab_id": "w1:t1", "agent": "claude",
                           "agent_status": "idle", "cwd": self.wt, "foreground_cwd": self.wt}]}}}})
        self.wn("resume", REF, "--prompt", "continue", backend="tui")
        c = self.calls()
        self.assertIn(["tui", "tab", "focus", "w1:t1"], c)
        self.assertIn(["tui", "agent", "prompt", "mr5", "continue"], c)
        self.assertFalse([x for x in c if x[0] in ("app", "hc")])

    def test_none_backend_refuses_and_touches_nothing(self):
        out = self.wn("resume", REF, backend="none", expect=1)
        self.assertIn("not inside Herdr", out)
        self.assertEqual(self.calls(), [])

    def test_dry_run_outside_herdr_still_shows_the_plan(self):
        out = self.wn("resume", REF, "--dry-run", backend="none")
        self.assertIn("RESUME " + REF, out)
        self.assertEqual(self.calls(), [])

    def test_briefing_flag_without_meta_works(self):
        """Regression: `resume … --briefing` used to fail with '--meta: expected one argument'."""
        self.world(**self.live_tab_world("idle"))
        out = self.wn("resume", REF, "--briefing")
        self.assertNotIn("expected one argument", out)
        self.assertIn("## " + REF, out)
        self.assertIn("tab: proj!5 · Make it work (idle)", out)
        self.assertIn("live state unavailable", out)      # glab is the failing fake: reported, not fatal

    def test_briefing_with_meta_and_target_less_form(self):
        self.world(**self.live_tab_world("idle"))
        out = self.wn("resume", REF, "--briefing", "--meta", self.meta)
        self.assertIn("## " + REF, out)
        self.assertNotIn("live state unavailable", out)

    def test_briefing_outside_herdr_says_unknown(self):
        out = self.wn("briefing", REF, backend="none")
        self.assertIn("tab: unknown (not inside Herdr)", out)
        self.assertEqual(self.calls(), [])


class TestStamp(Base):
    def setUp(self):
        super().setUp()
        self.start("--no-agent", backend="none")

    def agent_world(self, cwd):
        return app_world(tabs=[("tbMe", "proj!5 · Make it work", "t3", "working", "claude-code")],
                         gets={"t3": {"state": "live", "status": {"state": "working"}, "cwd": cwd,
                                      "foreground": {"cwd": cwd}, "labels": {"claude.session": "sid-live"}}})

    def test_app_records_tab_and_session_from_the_calling_terminal(self):
        self.world(**self.agent_world(self.wt))
        out = json.loads(self.wn("stamp", "--ref", REF, env={"HC_TERMINAL_ID": "t3"}).strip().splitlines()[-1])
        self.assertTrue(out["recorded_session"])
        e = self.entry()
        self.assertEqual((e["tab"], e["session_id"], e["session_cwd"]), ("proj!5 · Make it work", "sid-live", self.wt))

    def test_app_other_worktree_is_left_alone(self):
        self.world(**self.agent_world("/somewhere/else"))
        out = json.loads(self.wn("stamp", "--ref", REF, env={"HC_TERMINAL_ID": "t3"}).strip().splitlines()[-1])
        self.assertFalse(out["recorded_session"])
        self.assertIn("tab/session left unchanged", out["session_note"])
        self.assertNotIn("session_id", self.entry())

    def test_tui_records_by_pane_id(self):
        self.world(**{"tui|tab list": {"out": {"result": {"tabs": [{"tab_id": "w1:t1", "label": "proj!5 · Make it work"}]}}},
                      "tui|agent list": {"out": {"result": {"agents": [
                          {"name": "mr5", "pane_id": "w1:p1", "tab_id": "w1:t1", "agent": "claude", "agent_status": "idle",
                           "cwd": self.wt, "foreground_cwd": self.wt,
                           "agent_session": {"kind": "id", "value": "sid-tui"}}]}}}})
        out = json.loads(self.wn("stamp", "--ref", REF, backend="tui", env={"HERDR_PANE_ID": "w1:p1"}).strip().splitlines()[-1])
        self.assertTrue(out["recorded_session"])
        self.assertEqual(self.entry()["session_id"], "sid-tui")

    def test_outside_herdr_stamps_the_note_only(self):
        out = json.loads(self.wn("stamp", "--ref", REF, backend="none").strip().splitlines()[-1])
        self.assertFalse(out["recorded_session"])
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
