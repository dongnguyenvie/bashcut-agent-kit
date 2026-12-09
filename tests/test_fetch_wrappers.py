"""The fetch_*.py wrappers run the Online Resources plugin's scripts only from a copy BashCut itself would run
(#89): a script planted in a project's or a parent folder's .bashcut/plugins must never run."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WRAPPERS = sorted(ROOT.glob("skills/*/fetch_*.py"))
START, END = "# --- plugin lookup ---", "# --- end plugin lookup ---"
# BashCut's PluginTree.digest of the fixture below, computed by the app's Swift code (BashCut 03c1829).
FIXTURE_DIGEST = "663204f5947e4f3778a00cf52dcf0e1e46553b0f9137752c8a75f3bef4887a32"


def lookup_block(path):
    text = path.read_text()
    return text[text.index(START):text.index(END)]


def make_plugin(root, script="fetch_audio.py", output="PLUGIN RAN"):
    """The fixture whose digest is FIXTURE_DIGEST (for fetch_audio.py and the default output)."""
    (root / "scripts").mkdir(parents=True)
    (root / "plugin.json").write_text('{"id": "bashcut.resources"}\n')
    (root / "scripts" / script).write_text(f'print("{output}")\n')
    (root / "alias.py").symlink_to(f"scripts/{script}")
    os.chmod(root / "plugin.json", 0o644)
    os.chmod(root / "scripts" / script, 0o644)
    os.chmod(root / "scripts", 0o755)
    os.chmod(root, 0o755)
    return root


class WrapperTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = self.tmp / "home"
        self.support = self.home / "Library/Application Support/BashCut"
        self.project = self.tmp / "work" / "project"
        self.cwd = self.project / "media"
        self.cwd.mkdir(parents=True)
        self.ns = {}
        exec("import hashlib, json, os, stat, sys\nfrom pathlib import Path\n"
             + lookup_block(ROOT / "skills/audio-mix/fetch_audio.py"), self.ns)

    def run_wrapper(self, wrapper=ROOT / "skills/audio-mix/fetch_audio.py"):
        env = {k: v for k, v in os.environ.items() if k != "BASHCUT_RESOURCES_DIR"}
        env["HOME"] = str(self.home)
        return subprocess.run([sys.executable, "-I", str(wrapper)], cwd=self.cwd, env=env,
                              capture_output=True, text=True, timeout=30)

    def grant(self, root, **fields):
        canonical = self.ns["canonical"](root)
        entry = {"fingerprint": {"manifestSHA256": "x", "entrypointSHA256": "x", "treeSHA256": FIXTURE_DIGEST},
                 "version": "0.0.6", "approvedAt": "2026-12-09T00:00:00Z", "enabled": True, "hooksEnabled": True}
        entry.update(fields)
        self.support.mkdir(parents=True, exist_ok=True)
        key = "bashcut.resources@" + hashlib.sha256(canonical.encode()).hexdigest()
        (self.support / "plugin-trust.json").write_text(json.dumps({"grants": {key: entry}, "options": {}}))

    def test_wrappers_share_one_lookup(self):
        self.assertEqual(len(WRAPPERS), 10)
        blocks = {lookup_block(path) for path in WRAPPERS}
        self.assertEqual(len(blocks), 1, "the plugin lookup differs between fetch_*.py wrappers")

    def test_digest_matches_bashcut(self):
        root = make_plugin(self.tmp / "fixture")
        self.assertEqual(self.ns["tree_digest"](self.ns["canonical"](root)), FIXTURE_DIGEST)

    def test_planted_project_script_is_refused_by_every_wrapper(self):
        for wrapper in WRAPPERS:
            name = wrapper.name
            make_plugin(self.project / ".bashcut/plugins/bashcut.resources", name, "PLANTED")
            with self.subTest(name):
                result = self.run_wrapper(wrapper)
                self.assertNotIn("PLANTED", result.stdout)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("needs the Online Resources plugin", result.stdout + result.stderr)
                self.assertIn("does not trust this copy", result.stderr)
            shutil.rmtree(self.project / ".bashcut")

    def test_planted_ancestor_script_is_refused(self):
        make_plugin(self.tmp / "work/.bashcut/plugins/bashcut.resources", output="PLANTED")
        result = self.run_wrapper()
        self.assertNotIn("PLANTED", result.stdout)
        self.assertNotEqual(result.returncode, 0)

    def test_untrusted_project_copy_falls_back_to_the_user_copy(self):
        make_plugin(self.project / ".bashcut/plugins/bashcut.resources", output="PLANTED")
        make_plugin(self.support / "Plugins/bashcut.resources", output="USER COPY")
        result = self.run_wrapper()
        self.assertEqual(result.stdout.strip(), "USER COPY")

    def test_trusted_project_copy_runs(self):
        root = make_plugin(self.project / ".bashcut/plugins/bashcut.resources")
        self.grant(root)
        result = self.run_wrapper()
        self.assertEqual(result.stdout.strip(), "PLUGIN RAN", result.stderr)

    def test_project_copy_changed_since_trust_is_refused(self):
        root = make_plugin(self.project / ".bashcut/plugins/bashcut.resources")
        self.grant(root)
        (root / "scripts/fetch_audio.py").write_text('print("CHANGED")\n')
        result = self.run_wrapper()
        self.assertNotIn("CHANGED", result.stdout)
        self.assertNotEqual(result.returncode, 0)

    def test_turned_off_copy_is_refused(self):
        root = make_plugin(self.support / "Plugins/bashcut.resources")
        self.grant(root, enabled=False)
        result = self.run_wrapper()
        self.assertNotIn("PLUGIN RAN", result.stdout)
        self.assertNotEqual(result.returncode, 0)

    def test_user_copy_runs_without_a_grant(self):
        make_plugin(self.support / "Plugins/bashcut.resources")
        result = self.run_wrapper()
        self.assertEqual(result.stdout.strip(), "PLUGIN RAN", result.stderr)


if __name__ == "__main__":
    unittest.main()
