"""The install: what lands in the folder, and the collision that emptied the launcher.

Windows file names are case-insensitive. A command shim called burhan.cmd and a window
launcher called Burhan.cmd are one file there, so the second write wins. In a fresh
install the shim won: the launcher became an 84-byte command and double-clicking it
printed nothing and opened no window. These tests are about that, and about the command
still working after it.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import install

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)


class Install(unittest.TestCase):
    def test_the_command_is_not_called_the_same_thing_as_the_window(self):
        self.assertEqual(install.shim_name("nt"), "burhan.bat")
        self.assertEqual(install.shim_name("posix"), "burhan")
        # the whole point: on Windows these two must not be one file
        self.assertNotEqual(install.shim_name("nt").lower(), "burhan.cmd")

    def test_no_two_shipped_names_are_one_file_on_windows(self):
        names = list(install.SHIP) + [install.shim_name("nt")]
        self.assertEqual(install.case_collisions(names), [],
                         "these names are the same file on a case-insensitive filesystem")
        # and the check itself has to bite
        self.assertEqual(install.case_collisions(["Burhan.cmd", "burhan.cmd"]),
                         [("Burhan.cmd", "burhan.cmd")])

    def test_the_launcher_survives_the_install_byte_for_byte(self):
        target = tempfile.mkdtemp(prefix="burhan-install-")
        self.addCleanup(shutil.rmtree, target, True)
        with open(os.path.join(TOOL, "Burhan.cmd"), "rb") as fh:
            before = fh.read()
        code = subprocess.run([sys.executable, os.path.join(TOOL, "install.py"),
                               "--target", target, "--no-path", "--quiet"],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=900)
        self.assertEqual(code.returncode, 0, code.stdout.decode("utf-8", "replace"))
        with open(os.path.join(target, "Burhan.cmd"), "rb") as fh:
            after = fh.read()
        self.assertEqual(hashlib.sha256(before).hexdigest(),
                         hashlib.sha256(after).hexdigest(),
                         "the install changed the window launcher")
        # the launcher is a launcher, not the command shim: it must still be the big file
        self.assertGreater(len(after), 600, "the launcher was replaced by a short shim")
        # and the command exists beside it under its own name
        self.assertTrue(os.path.isfile(os.path.join(target, install.shim_name())))

    def test_the_launcher_still_runs_the_command_when_it_is_given_arguments(self):
        with open(os.path.join(TOOL, "Burhan.cmd"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn('if not "%~1"=="" goto cli', text)
        self.assertIn(':cli', text)
        self.assertIn('python "%~dp0burhan.py" %*', text)
        self.assertIn("exit /b %ERRORLEVEL%", text)
        # and with no arguments it is still the window
        self.assertIn("pythonw", text)
        self.assertIn("BURHAN_START_LOG", text)


if __name__ == "__main__":
    unittest.main()
