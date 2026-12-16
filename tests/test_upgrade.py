"""An update from an older install brings new files, and keeps his records.

The update he will actually run is done by the updater inside the version he already
has, not by the new one. So this test builds a previous install that does not know
about the window at all, gives it records, and lets that old updater install the
current tree. It then asserts the three things that matter: the version changed, the
new files arrived, and his numbers are exactly as he left them.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
WINDOW_FILES = ("burhan_ui.py", "burhan_ui.html", "burhan_worker.py",
        "burhan_status.py", "Burhan.cmd")


def run(tree, args, home, base=None):
    env = dict(os.environ)
    env["BURHAN_HOME"] = home
    env["PYTHONIOENCODING"] = "utf-8"
    if base:
        env["BURHAN_UPDATE_BASE"] = base
    proc = subprocess.run([sys.executable, os.path.join(tree, "burhan.py")] + args,
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=600)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def version_of(tree):
    with open(os.path.join(tree, "burhan.py"), encoding="utf-8") as fh:
        return re.search(r'VERSION = "([^"]+)"', fh.read()).group(1)


class Upgrade(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="burhan-upgrade-")
        self.home = os.path.join(self.root, "data")
        self.old = os.path.join(self.root, "old")
        os.makedirs(self.old)
        # an install from before the window existed: no ui files, an older version
        for name in os.listdir(TOOL):
            source = os.path.join(TOOL, name)
            if not os.path.isfile(source) or name in WINDOW_FILES or name == "manifest.json":
                continue
            shutil.copy2(source, os.path.join(self.old, name))
        path = os.path.join(self.old, "burhan.py")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        text = re.sub(r'VERSION = "[^"]*"', 'VERSION = "0.9.0"', text, count=1)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        sys.path.insert(0, self.old)
        import importlib
        import burhan_update
        importlib.reload(burhan_update)
        burhan_update.make_manifest(self.old, "0.9.0", "an install from before the window")
        sys.path.remove(self.old)
        sys.path.insert(0, TOOL)
        importlib.reload(burhan_update)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_the_old_install_updates_and_gains_the_window(self):
        for i in range(3):
            code, out = run(self.old, ["add", "--date", "2026-12-%02d" % (i + 1),
                                       "--platform", "tiktok",
                                       "--set", "reach=%d" % (2200 + i * 100)], self.home)
            self.assertEqual(code, 0, out)
        self.assertFalse(os.path.isfile(os.path.join(self.old, "burhan_ui.py")))

        code, out = run(self.old, ["update"], self.home, base=TOOL)
        self.assertEqual(code, 0, out)
        self.assertIn("updated from 0.9.0 to %s" % version_of(TOOL), out)
        self.assertEqual(version_of(self.old), version_of(TOOL))
        for name in WINDOW_FILES:
            self.assertTrue(os.path.isfile(os.path.join(self.old, name)),
                            "%s did not arrive in the update" % name)

        code, out = run(self.old, ["list"], self.home)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("tiktok"), 3, out)
        self.assertIn("2,400", out)

    def test_the_old_install_keeps_a_backup_of_what_it_replaced(self):
        code, out = run(self.old, ["update"], self.home, base=TOOL)
        self.assertEqual(code, 0, out)
        backups = [name for name in os.listdir(os.path.join(self.old, "data"))
                   if name.startswith("backup-0.9.0")]
        self.assertTrue(backups, os.listdir(os.path.join(self.old, "data")))
        self.assertTrue(os.path.isfile(os.path.join(self.old, "data", backups[0],
                                                    "burhan.py")))

    def test_the_manifest_never_names_a_folder(self):
        """The updater in 1.0.1 refuses any entry with a path in it, so the page has to
        sit beside the code rather than inside a folder."""
        with open(os.path.join(TOOL, "manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        for name in manifest["files"]:
            self.assertEqual(os.path.basename(name), name,
                             "%s carries a folder, which an older updater refuses" % name)


if __name__ == "__main__":
    unittest.main()
