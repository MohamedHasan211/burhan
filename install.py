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
        "burhan_ui.py", "burhan_ui.html", "burhan_worker.py", "burhan_status.py", "run.bat",
        "Burhan.cmd", "install.ps1", "install.py", "README.md",
        "manifest.json")

CMD_CONTENT = """@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
python "%~dp0burhan.py" %*
"""

SH_CONTENT = """#!/bin/sh
exec python3 "%s" "$@"
"""


def shim_name(platform_name=None):
    """What the `burhan` command is called inside the install folder.

    Windows file names are case-insensitive, so a shim called burhan.cmd lands on top
    of the Burhan.cmd that opens the window. Whichever is written last wins, and in a
    fresh install the shim won: the 1,248-byte launcher became an 84-byte command shim
    and the window could not be opened. The shim is therefore burhan.bat on Windows,
    where BAT comes before CMD in PATHEXT so `burhan` still runs the command line, and
    plain `burhan` everywhere else.
    """
    name = os.name if platform_name is None else platform_name
    return "burhan.bat" if name == "nt" else "burhan"


def case_collisions(names):
    """Names that would be the same file on a case-insensitive filesystem."""
    seen = {}
    clashes = []
    for name in names:
        key = name.lower()
        if key in seen and seen[key] != name:
            clashes.append((seen[key], name))
        seen.setdefault(key, name)
    return clashes


def default_target():
    if os.name == "nt":
        return os.path.join(os.environ.get("USERPROFILE", os.path.expanduser("~")), "burhan")
    return os.path.join(os.path.expanduser("~"), "burhan")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="install.py")
    parser.add_argument("--target")
    parser.add_argument("--no-path", action="store_true")
    parser.add_argument("--no-shortcut", action="store_true")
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
        destination = os.path.join(target, name.replace("/", os.sep))
        folder = os.path.dirname(destination)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        shutil.copy2(source, destination)
        copied.append(name)


    clashes = case_collisions(copied + [shim_name()])
    if clashes:
        print("refusing to install: these names are the same file on Windows: %s" %
              ", ".join("%s and %s" % pair for pair in clashes))
        return 1
    shim = os.path.join(target, shim_name())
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

    if not args.no_shortcut and os.name == "nt":
        shortcut = make_shortcut(target, quiet=args.quiet)
        if shortcut and not args.quiet:
            print("desktop shortcut: %s" % shortcut)

    if not args.quiet:
        print("")
        print("open it: double-click Burhan.cmd in %s, or the Burhan icon on the desktop." % target)
        print("from a terminal:  burhan ui")
    return 0


def make_shortcut(target, quiet=False):
    """A desktop icon for the window, made with Windows' own shortcut object.

    Best effort on purpose: if PowerShell refuses, the install still succeeded and
    Burhan.cmd is right there to double-click. It never reports a shortcut it did not
    see created.
    """
    if os.name != "nt":
        return None
    desktop = os.path.join(os.environ.get("USERPROFILE", os.path.expanduser("~")), "Desktop")
    if not os.path.isdir(desktop):
        return None
    link = os.path.join(desktop, "Burhan.lnk")
    cmd_path = os.path.join(target, "Burhan.cmd")
    script = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');"
        "$s.TargetPath='%s';$s.WorkingDirectory='%s';"
        "$s.IconLocation='%%SystemRoot%%\\System32\\shell32.dll,13';$s.Save()"
        % (link.replace("'", "''"), cmd_path.replace("'", "''"),
           target.replace("'", "''")))
    try:
        proc = subprocess.run(["powershell", "-NoProfile", "-Command", script],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        if proc.returncode == 0 and os.path.isfile(link):
            return link
    except Exception:
        pass
    if not quiet:
        print("could not make a desktop shortcut. Drag %s to the desktop yourself." % cmd_path)
    return None


if __name__ == "__main__":
    sys.exit(main())
