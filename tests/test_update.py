"""The update path, proven end to end from the first version.

A copy of the tool is installed into a temporary folder, a newer version is
served over real HTTP from another folder, and the installed copy is asked to
update itself. Then a deliberately broken newer version is served, and the
update must refuse and leave the installed copy exactly as it was.

The manifest here is built with hashing written in this test file, not imported
from the code under test, so a bug in the tool's own manifest code cannot hide
by agreeing with itself.
"""
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
SHIP = ("burhan.py", "burhan_calc.py", "burhan_prob.py", "burhan_stats.py",
        "burhan_trend.py", "burhan_ratio.py", "burhan_store.py", "burhan_judge.py",
        "burhan_report.py", "burhan_update.py", "burhan_doctor.py", "burhan_selftest.py",
        "burhan_ui.py", "burhan_ui.html", "burhan_worker.py",
        "burhan_status.py", "run.bat", "Burhan.cmd", "install.ps1",
        "install.py", "README.md")


def copy_tree(dest):
    os.makedirs(dest, exist_ok=True)
    for name in SHIP:
        source = os.path.join(TOOL, name)
        if os.path.isfile(source):
            shutil.copy2(source, os.path.join(dest, name))
    return dest


def set_version(tree, version):
    """Rewrite the version line whatever it currently says."""
    path = os.path.join(tree, "burhan.py")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    text = re.sub(r'VERSION = "[^"]*"', 'VERSION = "%s"' % version, text, count=1)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def read_version(tree):
    with open(os.path.join(tree, "burhan.py"), encoding="utf-8") as fh:
        return re.search(r'VERSION = "([^"]+)"', fh.read()).group(1)


def write_manifest(tree, version, notes=""):
    files = {}
    for name in SHIP:
        path = os.path.join(tree, name)
        if os.path.isfile(path):
            with open(path, "rb") as fh:
                files[name] = hashlib.sha256(fh.read()).hexdigest()
    with open(os.path.join(tree, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"version": version, "notes": notes, "files": files}, fh, indent=1,
                  sort_keys=True)


def break_selftest(tree):
    path = os.path.join(tree, "burhan_selftest.py")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n\ndef _deliberately_broken():\n"
                 "    raise AssertionError('deliberately broken for the update test')\n"
                 "\n\nCHECKS.append(('deliberately broken check', _deliberately_broken))\n")


class Server(object):
    def __init__(self, directory):
        handler = functools.partial(QuietHandler, directory=directory)
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return "http://127.0.0.1:%d/" % self.httpd.server_address[1]

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()
        return False


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run(args, home, base=None, extra_env=None):
    env = dict(os.environ)
    env["BURHAN_HOME"] = home
    env["PYTHONIOENCODING"] = "utf-8"
    if base:
        env["BURHAN_UPDATE_BASE"] = base
    env.update(extra_env or {})
    proc = subprocess.run([sys.executable] + args, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=600)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


class Update(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="burhan-update-test-")
        self.current = read_version(TOOL)
        self.next = "9.9.9"
        self.broken = "9.9.10"
        self.app = copy_tree(os.path.join(self.root, "app"))       # the installed copy
        self.home = os.path.join(self.root, "data")
        write_manifest(self.app, self.current, "the version he installed")
        self.v2 = copy_tree(os.path.join(self.root, "v2"))
        set_version(self.v2, self.next)
        write_manifest(self.v2, self.next, "a newer version")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def version_of(self, tree):
        code, out = run([os.path.join(tree, "burhan.py"), "version"], self.home)
        self.assertEqual(code, 0, out)
        return out.split()[1]

    def test_a_fresh_install_passes_its_own_self_test(self):
        target = os.path.join(self.root, "installed")
        code, out = run([os.path.join(TOOL, "install.py"), "--target", target,
                         "--no-path"], self.home)
        self.assertEqual(code, 0, out)
        self.assertIn("passed", out)
        self.assertTrue(os.path.isfile(os.path.join(target, "burhan.py")))

    def test_update_from_the_first_version_lands(self):
        self.assertEqual(self.version_of(self.app), self.current)
        with Server(self.v2) as base:
            code, out = run([os.path.join(self.app, "burhan.py"), "update", "--check"],
                            self.home, base)
            self.assertEqual(code, 0, out)
            self.assertIn(self.next, out)
            self.assertIn("run `burhan update` to install it", out)
            self.assertEqual(self.version_of(self.app), self.current,
                             "checking must not install anything")

            code, out = run([os.path.join(self.app, "burhan.py"), "update"], self.home, base)
            self.assertEqual(code, 0, out)
            self.assertIn("updated from %s to %s" % (self.current, self.next), out)
            self.assertIn("passed its own self-test", out)
        self.assertEqual(self.version_of(self.app), self.next)
        backups = [name for name in os.listdir(os.path.join(self.app, "data"))
                   if name.startswith("backup-%s" % self.current)]
        self.assertTrue(backups, "the previous files were not kept")

    def test_update_lands_while_a_window_holds_its_port(self):
        # The window's own Update button runs this update from inside the running
        # server, with BURHAN_UI_PORT set to the port that server is listening on.
        # The staged self-test used to inherit that port, fail to bind it, and take
        # the whole update down with it, so the window could never update itself.
        # This test holds the port for real, exactly as the window does.
        import socket
        held = socket.socket()
        held.bind(("127.0.0.1", 0))
        held.listen(1)
        try:
            with Server(self.v2) as base:
                code, out = run([os.path.join(self.app, "burhan.py"), "update"],
                                self.home, base,
                                extra_env={"BURHAN_UI_PORT": str(held.getsockname()[1])})
                self.assertEqual(code, 0, out)
                self.assertIn("updated from %s to %s" % (self.current, self.next), out)
        finally:
            held.close()
        self.assertEqual(self.version_of(self.app), self.next)

    def test_update_to_a_broken_version_changes_nothing(self):
        self.test_update_from_the_first_version_lands()
        v3 = copy_tree(os.path.join(self.root, "v3"))
        set_version(v3, self.broken)
        break_selftest(v3)
        write_manifest(v3, self.broken, "deliberately broken")
        with Server(v3) as base:
            code, out = run([os.path.join(self.app, "burhan.py"), "update"], self.home, base)
            self.assertEqual(code, 1, out)
            self.assertIn("failed its own self-test", out)
            self.assertIn("nothing was changed", out)
        self.assertEqual(self.version_of(self.app), self.next)

    def test_a_file_that_does_not_match_its_hash_is_refused(self):
        with open(os.path.join(self.v2, "burhan_prob.py"), "a", encoding="utf-8") as fh:
            fh.write("\n# changed after the manifest was written\n")
        with Server(self.v2) as base:
            code, out = run([os.path.join(self.app, "burhan.py"), "update"], self.home, base)
            self.assertEqual(code, 1, out)
            self.assertIn("does not match its hash", out)
        self.assertEqual(self.version_of(self.app), self.current)

    def test_nothing_to_do_when_already_newest(self):
        with Server(self.app) as base:
            code, out = run([os.path.join(self.app, "burhan.py"), "update"], self.home, base)
            self.assertEqual(code, 0, out)
            self.assertIn("newest version", out)

    def test_an_unreachable_source_is_reported_not_raised(self):
        code, out = run([os.path.join(self.app, "burhan.py"), "update", "--check"],
                        self.home, "http://127.0.0.1:9/")
        self.assertEqual(code, 1, out)
        self.assertIn("could not check", out)


if __name__ == "__main__":
    unittest.main()
