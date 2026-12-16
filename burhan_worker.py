"""burhan_worker -- the folder watch, continued after the window is closed.

The window already reads the CSV files he exports from a platform: `burhan watch` reads
a folder and keeps reading it as new files arrive, and `burhan ingest` reads it once.
This file runs that same loop with no console and no window, so the reading continues
while the window is shut, and it writes down what it did so the window can show it.

Nothing new is queued: the work is the files in the folder he points the tool at. The
worker never fetches anything, never reads an account, and never installs an update.

Every line it writes goes to data/worker.log, one JSON object per line:
  start        pid, version, folder, every, data file
  item-start   name, size
  item-end     name, outcome (read / skipped / failed), records or reason, error
  heartbeat    waiting count, every loop
  respawn      attempt, the reason the previous worker stopped, backoff (from the
               supervisor, so a worker that starts and produces nothing is visible)
  stop         reason, and the error and where it came from when it was an error

Usage, all of it usable without a console:
  pythonw burhan_worker.py --supervise --folder "C:\\Users\\me\\exports"   the way in
  pythonw burhan_worker.py --folder ...                                   one worker
  python  burhan_worker.py --status                                        what it did
"""
import datetime
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback

import burhan_store as ST

LOCK = "worker.lock"
SUP_LOCK = "supervisor.lock"
LOG = "worker.log"
STOP = "worker.stop"
DEFAULT_EVERY = 20
MAX_RESPAWNS = 5


# ------------------------------------------------------------------- small helpers

def stamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def paths(store):
    folder = os.path.dirname(os.path.abspath(store.path))
    return {
        "log": os.path.join(folder, LOG),
        "lock": os.path.join(folder, LOCK),
        "sup_lock": os.path.join(folder, SUP_LOCK),
        "stop": os.path.join(folder, STOP),
    }


def write_line(log_path, kind, **fields):
    """One JSON object per line. Never raises: a worker that cannot log still runs."""
    record = {"kind": kind, "ts": stamp(), "pid": os.getpid()}
    record.update(fields)
    try:
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def pid_alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        try:
            import ctypes
            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
            if not handle:
                return False
            code = ctypes.c_ulong()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(handle)
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        except Exception:  # noqa: BLE001 - an unknown process is not a live one
            return False
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def read_lock(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def take_lock(path, label, log_path):
    """One worker at a time. Returns True when this process owns the lock."""
    held = read_lock(path)
    if held and held.get("pid") and held.get("pid") != os.getpid() and pid_alive(held["pid"]):
        write_line(log_path, "start-refused", label=label,
                   reason="another %s is already running (pid %s since %s)" %
                          (label, held.get("pid"), held.get("ts")))
        return False
    if held:
        write_line(log_path, "lock-taken-over", label=label,
                   reason="the lock said pid %s since %s and that process is gone" %
                          (held.get("pid"), held.get("ts")))
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"pid": os.getpid(), "ts": stamp(), "label": label}, fh)
    except OSError as exc:
        write_line(log_path, "lock-failed", label=label, reason=str(exc))
        return False
    return True


def release_lock(path):
    try:
        held = read_lock(path)
        if held and held.get("pid") == os.getpid():
            os.remove(path)
    except OSError:
        pass


# ------------------------------------------------------------------- the work itself

def folder_of(store):
    return str(store.settings().get("watch_folder") or "")


def every_of(store):
    try:
        return max(5, int(store.settings().get("watch_every") or DEFAULT_EVERY))
    except (TypeError, ValueError):
        return DEFAULT_EVERY


def digest_of(path):
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:12]
    except OSError:
        return None


def pending_files(store, folder):
    """The CSVs in the folder that this data file has not read yet, oldest name first."""
    if not folder or not os.path.isdir(folder):
        return []
    out = []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".csv"):
            continue
        full = os.path.join(folder, name)
        if not os.path.isfile(full):
            continue
        digest = digest_of(full)
        if digest and store.was_ingested(digest):
            continue
        out.append((name, full, digest))
    return out


def read_one(store, name, full, digest, log_path):
    write_line(log_path, "item-start", name=name, digest=digest,
               size=os.path.getsize(full) if os.path.exists(full) else None)
    started = time.time()
    try:
        result = store.import_csv(full)
        if result.get("skipped"):
            write_line(log_path, "item-end", name=name, digest=digest, outcome="skipped",
                       reason=result.get("skipped"), seconds=round(time.time() - started, 2))
            return "skipped"
        store.save()
        write_line(log_path, "item-end", name=name, digest=digest, outcome="read",
                   records=result.get("added", 0), seconds=round(time.time() - started, 2))
        return "read"
    except Exception as exc:  # noqa: BLE001 - a bad file is an item outcome, not a crash
        where = traceback.format_exc().strip().splitlines()[-2].strip()
        write_line(log_path, "item-end", name=name, digest=digest, outcome="failed",
                   reason="%s: %s" % (type(exc).__name__, exc), error=where,
                   seconds=round(time.time() - started, 2))
        return "failed"


def loop(store, folder, every, log_path, stop_path, once=False):
    write_line(log_path, "start", version=_version(), folder=folder, every=every,
               data=store.path)
    while True:
        if os.path.exists(stop_path):
            write_line(log_path, "stop", reason="asked to stop from the window")
            return 0
        if not folder:
            write_line(log_path, "heartbeat", waiting=None,
                       reason="no folder has been set")
        elif not os.path.isdir(folder):
            write_line(log_path, "heartbeat", waiting=None,
                       reason="the folder is not there: %s" % folder)
        else:
            for name, full, digest in pending_files(store, folder):
                read_one(store, name, full, digest, log_path)
            write_line(log_path, "heartbeat", waiting=len(pending_files(store, folder)))
        if once:
            write_line(log_path, "stop", reason="one pass, as asked")
            return 0
        deadline = time.time() + every
        while time.time() < deadline:
            if os.path.exists(stop_path):
                write_line(log_path, "stop", reason="asked to stop from the window")
                return 0
            time.sleep(0.5)


def _version():
    try:
        import burhan
        return burhan.VERSION
    except Exception:  # noqa: BLE001 - a version we cannot read is written as unknown
        return "unknown"


# ------------------------------------------------------------------- the supervisor

def supervise(store, folder, every, log_path, paths_, argv_rest):
    """Start the worker, and start it again if it stops without being asked to.

    The respawn line carries the reason the last one stopped, so a worker that starts
    and produces nothing is visible as exactly that rather than as silence.
    """
    if not take_lock(paths_["sup_lock"], "supervisor", log_path):
        return 1
    write_line(log_path, "supervisor-start", folder=folder, every=every,
               data=store.path)
    attempt = 0
    try:
        while True:
            if os.path.exists(paths_["stop"]):
                write_line(log_path, "supervisor-stop", reason="asked to stop from the window")
                try:
                    os.remove(paths_["stop"])
                except OSError:
                    pass
                return 0
            code = _run_worker_child(folder, every)
            if os.path.exists(paths_["stop"]):
                write_line(log_path, "supervisor-stop", reason="the worker was asked to stop")
                try:
                    os.remove(paths_["stop"])
                except OSError:
                    pass
                return 0
            attempt += 1
            if attempt > MAX_RESPAWNS:
                write_line(log_path, "supervisor-stop",
                           reason="the worker stopped %d times; not starting it again" % attempt,
                           last_exit=code)
                return 1
            backoff = min(60, 5 * attempt)
            write_line(log_path, "respawn", attempt=attempt, exit_code=code,
                       backoff=backoff,
                       reason="the worker exited with %s; starting it again in %ds "
                              "(attempt %d of %d)" % (code, backoff, attempt, MAX_RESPAWNS))
            time.sleep(backoff)
    except KeyboardInterrupt:
        write_line(log_path, "supervisor-stop", reason="stopped from a keyboard")
        return 0
    finally:
        release_lock(paths_["sup_lock"])


def _run_worker_child(folder, every):
    args = [sys.executable, os.path.abspath(__file__), "--worker"]
    if folder:
        args += ["--folder", folder]
    args += ["--every", str(every)]
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    try:
        proc = subprocess.Popen(args, **kwargs)
        return proc.wait()
    except Exception as exc:  # noqa: BLE001 - a worker that cannot start is an exit code
        return "could not start the worker: %s: %s" % (type(exc).__name__, exc)


# ------------------------------------------------------------------- the way in

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    store = ST.Store().load()
    places = paths(store)
    folder = ""
    every = every_of(store)
    supervise_flag = "--supervise" in argv
    once = "--once" in argv
    for flag in ("--folder", "--every"):
        if flag in argv:
            value = argv[argv.index(flag) + 1]
            if flag == "--folder":
                folder = value
            else:
                every = max(5, int(value))
    if not folder:
        folder = folder_of(store)

    if "--status" in argv:
        import burhan_status
        state = burhan_status.describe(store)
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return 0

    if supervise_flag:
        return supervise(store, folder, every, places["log"], places, argv)

    if not take_lock(places["lock"], "worker", places["log"]):
        return 1
    try:
        return loop(store, folder, every, places["log"], places["stop"], once=once)
    except Exception as exc:  # noqa: BLE001 - the log must carry the reason
        where = traceback.format_exc().strip().splitlines()[-2].strip()
        write_line(places["log"], "stop", reason="%s: %s" % (type(exc).__name__, exc),
                   error=where)
        return 1
    finally:
        release_lock(places["lock"])


if __name__ == "__main__":
    raise SystemExit(main())
