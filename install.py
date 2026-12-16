#!/usr/bin/env python3
"""install.py -- put the tool where it lives, then make it prove it works there.

It copies the files, writes the command shim, runs the installed copy's own
self-test, and prints what it found. If the self-test fails the install says so
and exits non-zero rather than reporting success.

    python install.py                 install for this user, add the command to PATH
    python install.py --no-path       install without touching PATH
    python install.py --target DIR    install somewhere else (used by the tests)
"""
import argparse
import os
import shutil
import subprocess
import sys

SHIP = ("burhan.py", "burhan_calc.py", "burhan_prob.py", "burhan_stats.py",
        "burhan_trend.py", "burhan_ratio.py", "burhan_store.py", "burhan_judge.py",
        "burhan_report.py", "burhan_update.py", "burhan_doctor.py", "burhan_selftest.py",
        "run.bat", "install.ps1", "install.py", "README.md", "manifest.json")

CMD_CONTENT = """@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
python "%~dp0burhan.py" %*
"""

SH_CONTENT = """#!/bin/sh
exec python3 "%s" "$@"
"""


def default_target():
    if os.name == "nt":
        return os.path.join(os.environ.get("USERPROFILE", os.path.expanduser("~")), "burhan")
    return os.path.join(os.path.expanduser("~"), "burhan")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="install.py")
    parser.add_argument("--target")
    parser.add_argument("--no-path", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    here = os.path.dirname(os.path.abspath(__file__))
    target = args.target or default_target()
    if not os.path.isdir(target):
        os.makedirs(target)

    copied = []
    for name in SHIP:
        source = os.path.join(here, name)
        if not os.path.isfile(source):
            continue
        shutil.copy2(source, os.path.join(target, name))
        copied.append(name)

    shim = os.path.join(target, "burhan.cmd" if os.name == "nt" else "burhan")
    if os.name == "nt":
        with open(shim, "w", encoding="utf-8", newline="\r\n") as fh:
            fh.write(CMD_CONTENT)
    else:
        with open(shim, "w", encoding="utf-8") as fh:
            fh.write(SH_CONTENT % os.path.join(target, "burhan.py"))
        os.chmod(shim, 0o755)

    if not args.quiet:
        print("installed %d files to %s" % (len(copied), target))
        print("command: %s" % shim)

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run([sys.executable, os.path.join(target, "burhan.py"), "selftest",
                           "--quiet"], env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=900)
    output = proc.stdout.decode("utf-8", "replace").strip()
    if not args.quiet:
        print(output)
    if proc.returncode != 0:
        print("install failed: the installed copy did not pass its own self-test.")
        print(output[-2000:])
        return 1

    if not args.no_path and os.name == "nt":
        try:
            subprocess.run(["setx", "PATH", os.environ.get("PATH", "") + ";" + target],
                           check=False, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=60)
            print("added %s to PATH. Open a new terminal for it to take effect." % target)
        except Exception as exc:  # noqa: BLE001 - a PATH that did not change is reported
            print("could not change PATH (%s). Run the command by its full path, or add "
                  "%s to PATH by hand." % (exc, target))
    elif not args.no_path:
        print("add %s to PATH, or run %s directly." % (target, shim))

    if not args.quiet:
        print("")
        print("next:  burhan add --set reach=2200   then   burhan judge --all")
    return 0


if __name__ == "__main__":
    sys.exit(main())
