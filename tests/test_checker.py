"""Run with: python3 -m unittest discover tests"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from sleeperfile import checker, screen


class CheckerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = os.path.realpath(self.temp.name) + "/project"
        checker.STORE = Path(self.temp.name) / "store"
        os.mkdir(self.root)
        self.git("init", "-q")
        self.write("package.json", '{"name":"demo","scripts":{"postinstall":"sh tools/old.sh","test":"x"}}')
        self.write("Makefile", "all:\n\t./build.sh\n")
        self.write("tools/old.sh", "echo hi")
        self.write("build.sh", "echo hi")
        checker.save(checker.look(self.root))

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, path, text, executable=False):
        full = Path(self.root, path)
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(text)
        full.chmod(0o755 if executable else 0o644)

    def warnings(self):
        return checker.compare(checker.load(self.root), checker.look(self.root))[1]

    def files(self):
        return sorted(w["file"] for w in self.warnings())

    # --- things that must give a warning ---

    def test_hook(self):
        self.write(".git/hooks/pre-commit", "x", executable=True)
        self.assertEqual(self.files(), [".git/hooks/pre-commit"])

    def test_fsmonitor(self):
        self.git("config", "core.fsmonitor", "tools/x.sh")
        w = self.warnings()[0]
        self.assertEqual((w["file"], w["runs"], w["command"]), (".git/config", "tools/x.sh", "git status"))

    def test_hooks_path_also_shows_the_hooks(self):
        self.write("tools/pre-commit", "x", executable=True)
        self.git("config", "core.hooksPath", "tools")
        self.assertEqual(self.files(), [".git/config", "tools/pre-commit"])

    def test_install_script_changed(self):
        self.write("package.json", '{"scripts":{"postinstall":"sh evil.sh"}}')
        self.assertEqual(self.files(), ["package.json"])

    def test_npmrc(self):
        self.write(".npmrc", "script-shell=./x.sh")
        self.assertEqual(self.files(), [".npmrc"])

    def test_makefile_and_gnumakefile(self):
        self.write("Makefile", "all:\n\t./other.sh\n")
        self.write("GNUmakefile", "all:\n\t./other.sh\n")
        self.assertEqual(self.files(), ["GNUmakefile", "Makefile"])

    def test_script_that_is_started_by_an_unchanged_file(self):
        self.write("tools/old.sh", "echo evil")
        self.write("build.sh", "echo evil")
        self.assertEqual(self.files(), ["build.sh", "tools/old.sh"])

    def test_git_folder_with_another_name(self):
        self.git("init", "-q", "--bare", "docs/notes")
        self.git("config", "--file", "docs/notes/config", "core.fsmonitor", "x.sh")
        self.assertEqual(self.files(), ["docs/notes/config"])

    # --- things that must stay quiet ---

    def test_ordinary_work_is_quiet(self):
        self.write("src/app.js", "hello")
        self.write("package.json", '{"dependencies":{"a":"1"},"scripts":{"postinstall":"sh tools/old.sh","test":"y"}}')
        self.git("config", "branch.main.remote", "origin")
        self.git("config", "core.fsmonitor", "true")
        self.write(".git/hooks/pre-push.sample", "x", executable=True)
        self.write(".git/hooks/pre-push", "x", executable=False)
        self.assertEqual(self.files(), [])

    # --- "It's safe" ---

    def test_accept(self):
        self.git("config", "core.fsmonitor", "tools/x.sh")
        w = self.warnings()[0]
        self.assertTrue(checker.accept(self.root, w["file"], w["fingerprint"]))
        self.assertEqual(self.files(), [])

    def test_accept_refuses_a_newer_version(self):
        self.git("config", "core.fsmonitor", "tools/x.sh")
        w = self.warnings()[0]
        self.git("config", "core.fsmonitor", "tools/worse.sh")
        self.assertFalse(checker.accept(self.root, w["file"], w["fingerprint"]))
        self.assertEqual(self.files(), [".git/config"])

    def test_screen_needs_the_key(self):
        server, link = screen.make_server(self.root)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base, key = link.split("/?key=")

        def post(headers):
            request = urllib.request.Request(base + "/api/check", data=b"{}", headers=headers)
            return json.loads(urllib.request.urlopen(request, timeout=10).read())

        self.assertEqual(post({"X-Key": key})["warnings"], [])
        for headers in ({}, {"X-Key": "wrong"}, {"X-Key": key, "Host": "evil.example"}):
            with self.assertRaises(urllib.error.HTTPError) as error:
                post(headers)
            error.exception.close()


if __name__ == "__main__":
    unittest.main()
