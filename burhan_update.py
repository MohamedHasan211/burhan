"""burhan_update -- the update path, working from the first version he installs.

An update downloads the manifest, downloads every file it names, checks each
file's sha256 against the manifest, runs the new tree's own self-test in a
staging folder, and only then copies it over the installed one, keeping the old
files in data/backups. If any step fails the installed tree is untouched and the
reason is printed. That is the whole promise: an update either lands working or
does not land.

BURHAN_UPDATE_BASE points the updater at another folder or URL, which is how the
tests prove the path without touching GitHub.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

REPO = "MohamedHasan211/burhan"
DEFAULT_BASE = "https://raw.githubusercontent.com/%s/main/" % REPO
MANIFEST = "manifest.json"
SHIP = ("burhan.py", "burhan_calc.py", "burhan_prob.py", "burhan_stats.py",
        "burhan_trend.py", "burhan_ratio.py", "burhan_store.py", "burhan_judge.py",
        "burhan_report.py", "burhan_update.py", "burhan_doctor.py", "burhan_selftest.py",
        "burhan_ui.py", "burhan_ui.html",
        "burhan_worker.py", "burhan_status.py",
        "run.bat", "Burhan.cmd", "install.ps1", "install.py", "README.md")


def tool_dir():
    return os.path.dirname(os.path.abspath(__file__))


def base():
    return os.environ.get("BURHAN_UPDATE_BASE") or DEFAULT_BASE


def _read(base_url, name, timeout=30):
    if "://" not in base_url:
        if not os.path.isdir(base_url):
            raise ValueError("no such folder: %s" % base_url)
        with open(os.path.join(base_url, name), "rb") as fh:
            return fh.read()
    if os.path.isdir(base_url):
        path = os.path.join(base_url, name)
        with open(path, "rb") as fh:
            return fh.read()
    url = base_url.rstrip("/") + "/" + name
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read()


def version_tuple(text):
    parts = []
    for chunk in str(text).strip().split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def read_manifest(base_url=None):
    raw = _read(base_url or base(), MANIFEST)
    return json.loads(raw.decode("utf-8"))


def check(local_version, base_url=None):
    """What is on the other side, and whether it is newer. Never raises on a network error."""
    try:
        manifest = read_manifest(base_url)
    except Exception as exc:
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc),
                "base": base_url or base()}
    remote = manifest.get("version", "0.0.0")
    return {"ok": True, "remote": remote, "local": local_version,
            "newer": version_tuple(remote) > version_tuple(local_version),
            "notes": manifest.get("notes", ""), "base": base_url or base(),
            "files": sorted(manifest.get("files", {}))}


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def apply(local_version, base_url=None, keep_backup=True):
    """Download, verify, self-test, then install. Returns a dict describing what happened."""
    base_url = base_url or base()
    result = {"ok": False, "from": local_version, "base": base_url}
    try:
        manifest = read_manifest(base_url)
    except Exception as exc:
        result["error"] = "could not read the manifest: %s" % exc
        return result
    remote = manifest.get("version", "0.0.0")
    result["to"] = remote
    if version_tuple(remote) <= version_tuple(local_version):
        result.update({"ok": True, "changed": False,
                       "message": "already on the newest version"})
        return result
    files = manifest.get("files") or {}
    if not files:
        result["error"] = "the manifest names no files"
        return result
    staging = tempfile.mkdtemp(prefix="burhan-update-")
    try:
        for name, digest in sorted(files.items()):
            if os.path.basename(name) != name or name.startswith("."):
                result["error"] = "the manifest names a path outside the tool: %s" % name
                return result
            try:
                data = _read(base_url, name)
            except Exception as exc:
                result["error"] = "could not download %s: %s" % (name, exc)
                return result
            if _sha256(data) != digest:
                result["error"] = ("%s does not match its hash in the manifest "
                                   "(got %s, expected %s)" % (name, _sha256(data)[:12],
                                                              str(digest)[:12]))
                return result
            with open(os.path.join(staging, name), "wb") as fh:
                fh.write(data)
        # the new tree proves itself before it is allowed to replace anything
        data_home = tempfile.mkdtemp(prefix="burhan-update-data-")
        env = dict(os.environ)
        env["BURHAN_HOME"] = data_home
        env["PYTHONIOENCODING"] = "utf-8"
        # The update is often run from inside the window, which is listening on this
        # port right now. The staged self-test must not try to take it.
        env.pop("BURHAN_UI_PORT", None)
        env.pop("BURHAN_UI_LOG", None)
        proc = subprocess.run([sys.executable, os.path.join(staging, "burhan.py"),
                               "selftest", "--quiet"], cwd=staging, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=600)
        output = proc.stdout.decode("utf-8", "replace")
        if proc.returncode != 0:
            result["error"] = "the new version failed its own self-test, so nothing changed"
            result["log"] = output[-1500:]
            return result
        backup = None
        if keep_backup:
            backup = os.path.join(tool_dir(), "data",
                                  "backup-%s-%s" % (local_version,
                                                    time.strftime("%Y%m%d-%H%M%S")))
            os.makedirs(backup, exist_ok=True)
            for name in files:
                current = os.path.join(tool_dir(), name)
                if os.path.isfile(current):
                    shutil.copy2(current, os.path.join(backup, name))
        for name in files:
            shutil.copy2(os.path.join(staging, name), os.path.join(tool_dir(), name))
        result.update({"ok": True, "changed": True, "backup": backup,
                       "files": sorted(files),
                       "message": "updated from %s to %s" % (local_version, remote)})
        return result
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def make_manifest(directory, version, notes=""):
    """Write manifest.json for a tree: the hash of every file that ships."""
    files = {}
    for name in SHIP:
        path = os.path.join(directory, name)
        if os.path.isfile(path):
            with open(path, "rb") as fh:
                files[name] = _sha256(fh.read())
    doc = {"version": version, "notes": notes, "files": files}
    with open(os.path.join(directory, MANIFEST), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1, sort_keys=True)
    return doc
