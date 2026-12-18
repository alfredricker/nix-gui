import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import core
import publish


class Commands(unittest.TestCase):
    def test_no_unconfigured_actions(self):
        cfg = dict(powerActions=[], systemHelper=None)
        for action in ["poweroff", "update", "rebuild", "unknown"]:
            with self.assertRaises(ValueError):
                core.command(cfg, action)

    def test_names_and_search(self):
        cfg = dict(channel="nixpkgs")
        for name in ["--all", "../test", "app;ls", "other#pkg"]:
            with self.assertRaises(ValueError):
                core.command(cfg, "add", name)
        self.assertEqual(core.command(cfg, "add", "foo.bar")[-1], "nixpkgs#foo.bar")
        self.assertEqual(core.command(cfg, "search", "c++")[-1], r"c\+\+")
        data = {"legacyPackages.x86_64-linux.foo.bar": {"description": "A"},
                "legacyPackages.x86_64-linux.foo": {"description": "B"}}
        self.assertEqual(core.results(json.dumps(data), "foo"), [("foo", "B"), ("foo.bar", "A")])

    def test_publish_off(self):
        with patch("core.subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")), \
                patch("publish.prepare") as prepare, patch("publish.push") as push:
            core.execute(dict(systemHelper="/test"), "update", "")
            prepare.assert_not_called()
            push.assert_not_called()


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.enterContext(patch.dict(os.environ, HOME=str(root), GIT_CONFIG_NOSYSTEM="1",
                                     GIT_CONFIG_GLOBAL=str(root / ".gitconfig")))
        self.enterContext(patch.multiple(publish, STATE=root, PENDING=root / "pending.json"))
        self.source = root / "source"
        self.source.mkdir()
        self.remote = root / "remote.git"
        self.repo = dict(remote=str(self.remote), branch="desktop")
        self.cfg = dict(publish=self.repo, systemSource=self.source, systemHelper="/test")
        self.git("init", "-b", "desktop")
        self.git("config", "--global", "user.name", "Tester")
        self.git("config", "--global", "user.email", "tester@example.org")
        (self.source / "flake.lock").write_text("{}")
        (self.source / "flake.nix").write_text("original")
        self.git("add", ".")
        self.git("commit", "-m", "initial")
        self.git("clone", "--bare", ".", str(self.remote))

    def git(self, *args):
        return publish.git(self.source, *args)

    def simulate_switch(self, code):
        run = subprocess.run
        marker = "NIX_GUI_LOCK=" + base64.b64encode(b'{"updated":1}').decode()

        def fake(args, **kwargs):
            if args[0] == "/run/wrappers/bin/pkexec":
                return subprocess.CompletedProcess(args, code, marker, "switch failed")
            return run(args, **kwargs)

        with patch("core.subprocess.run", fake):
            core.execute(self.cfg, "update", "")

    def test_switch_and_push(self):
        self.simulate_switch(0)
        self.assertEqual(publish.git(self.remote, "show", "desktop:flake.lock"), '{"updated":1}')
        self.assertEqual(publish.git(self.remote, "diff", "--name-only", "HEAD~", "HEAD"), "flake.lock")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(publish.PENDING.exists())

    def test_failed_switch(self):
        with self.assertRaisesRegex(RuntimeError, "switch failed"):
            self.simulate_switch(1)
        self.assertEqual(publish.git(self.remote, "show", "HEAD:flake.lock"), "{}")
        self.assertFalse(publish.PENDING.exists())

    def test_retry_after_rejection(self):
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!" + sys.executable + "\nexit(1)\n")
        hook.chmod(0o755)
        with self.assertRaisesRegex(RuntimeError, "publishing failed"):
            self.simulate_switch(0)
        hook.unlink()
        with self.assertRaisesRegex(RuntimeError, "another remote"):
            publish.push(dict(self.repo, branch="other"))
        publish.push(self.repo)
        self.assertFalse(publish.PENDING.exists())

    def test_snapshot_mismatch(self):
        (self.source / "extra.nix").write_text("extra")
        with self.assertRaisesRegex(RuntimeError, "file list differs"):
            publish.prepare(self.cfg)
        (self.source / "extra.nix").unlink()
        (self.source / "flake.nix").write_text("changed")
        with self.assertRaisesRegex(RuntimeError, "configuration differs"):
            publish.prepare(self.cfg)

    def test_remote_moved(self):
        revision = publish.prepare(self.cfg)
        publish.save(self.repo, revision, '{"updated":1}')
        self.git("commit", "--allow-empty", "-m", "another update")
        self.git("push", str(self.remote), "desktop")
        with self.assertRaisesRegex(RuntimeError, "Remote changed"):
            publish.push(self.repo)
        self.assertTrue(publish.PENDING.exists())
