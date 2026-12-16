"""burhan_status -- what the worker is doing, said in sentences the screen can print.

The screen shows four things and nothing else: what is waiting, what is running now,
what the last attempt did and why, and whether the worker itself is alive. Every one of
them is derived from the log the worker writes and from the folder it reads, so a number
on the screen is a count of rows on the screen and cannot disagree with them.

Three rules this file exists to keep:
  - one outcome per row: a file is waiting, or being read, or read, or skipped, or failed,
    never two of those at once;
  - unknown is a state, not a zero: when the log or the folder cannot answer, the screen
    says unknown and says why;
  - no sentence is written here that the data does not support.
"""
import datetime
import json
import os

import burhan_worker as W

RECENT = 400


def exit_text(code):
    """An exit code said the way a person reads it, with the number kept in brackets."""
    try:
        number = int(code)
    except (TypeError, ValueError):
        return "it stopped for a reason this file cannot read (%s)" % code
    if number == 0:
        return "it finished normally (code 0)"
    if number < 0:
        return ("it was killed by the system or by a stop signal (code %d)" % number)
    return "it exited with an error (code %d)" % number


def stop_text(reason):
    """Who or what stopped it, in his words."""
    text = str(reason or "").strip()
    if not text:
        return "no reason was written"
    if "asked to stop from the window" in text or "worker was asked to stop" in text:
        return "you stopped it from the window"
    if "one pass, as asked" in text:
        return "it finished one pass, as asked"
    if "stopped from a keyboard" in text:
        return "it was stopped from the keyboard"
    return text


def read_log(path, limit=RECENT):
    lines = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for raw in fh:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    lines.append(json.loads(raw))
                except ValueError:
                    lines.append({"kind": "unreadable", "ts": None, "raw": raw[:120]})
    except OSError:
        return []
    return lines[-limit:]


def _ago(text, now):
    if not text:
        return "at an unknown time"
    try:
        then = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return "at %s" % text
    seconds = int((now - then).total_seconds())
    if seconds < 0:
        return "at %s" % text
    if seconds < 60:
        return "1 second ago" if seconds == 1 else "%d seconds ago" % seconds
    if seconds < 3600:
        minutes = seconds // 60
        return "1 minute ago" if minutes == 1 else "%d minutes ago" % minutes
    if seconds < 86400:
        return "%d hours ago" % (seconds // 3600)
    return "%d days ago" % (seconds // 86400)


def _human_size(size):
    if size is None:
        return ""
    if size < 1024:
        return "%d bytes" % size
    return "%.1f KB" % (size / 1024.0)


def describe(store, now=None):
    now = now or datetime.datetime.now()
    places = W.paths(store)
    log = read_log(places["log"])
    folder = str(store.settings().get("watch_folder") or "")
    every = W.every_of(store)

    # ---------------------------------------------------------------- the worker
    lock = W.read_lock(places["lock"])
    last_heartbeat = None
    last_start = None
    last_stop = None
    last_respawn = None
    for line in log:
        kind = line.get("kind")
        if kind == "heartbeat":
            last_heartbeat = line
        elif kind == "start":
            last_start = line
        elif kind in ("stop", "supervisor-stop", "start-refused"):
            last_stop = line
        elif kind == "respawn":
            last_respawn = line

    worker = {"state": "unknown", "sentence": "", "history": "", "since": None,
              "pid": None, "lock": bool(lock)}
    if not log:
        worker["sentence"] = ("The worker has never run here: there is no log beside the "
                              "data file yet. Nothing is being read in the background.")
    elif last_stop and (not last_heartbeat or (last_stop.get("ts") or "") >= (last_heartbeat.get("ts") or "")):
        worker["state"] = "stopped"
        worker["since"] = last_stop.get("ts")
        worker["sentence"] = "The worker is stopped. %s %s." % (
            stop_text(last_stop.get("reason")).capitalize(),
            _ago(last_stop.get("ts"), now))
        if last_stop.get("error"):
            worker["sentence"] += " It stopped at %s." % last_stop["error"]
    elif last_heartbeat:
        age = _age_seconds(last_heartbeat.get("ts"), now)
        if age is not None and age <= max(90, every * 3):
            worker["state"] = "running"
            worker["pid"] = last_heartbeat.get("pid")
            worker["since"] = last_start.get("ts") if last_start else last_heartbeat.get("ts")
            worker["sentence"] = ("The worker is running (pid %s). Its last check was %s." %
                                  (last_heartbeat.get("pid"),
                                   _ago(last_heartbeat.get("ts"), now)))
        else:
            worker["state"] = "unknown"
            worker["sentence"] = (
                "It is not known whether the worker is running: it has written nothing "
                "since %s, which is longer than it should go quiet. It may have been "
                "killed, or the machine may have been asleep." %
                _ago(last_heartbeat.get("ts"), now))
    else:
        worker["sentence"] = ("The log has no start line and no check-in, so whether the "
                              "worker is running is unknown.")

    # History is history: it never sits inside the sentence that says what is true now.
    if last_respawn:
        backoff = last_respawn.get("backoff") or 0
        worker["history"] = "Earlier: %s %s. It was started again %s after that." % (
            exit_text(last_respawn.get("exit_code")),
            _ago(last_respawn.get("ts"), now),
            "straight away" if not backoff else "after %d seconds" % int(backoff))

    # ---------------------------------------------------------------- the folder
    folder_block = {"path": folder, "known": True, "sentence": "", "items": []}
    if not folder:
        folder_block["known"] = False
        folder_block["sentence"] = ("No folder has been set, so the worker has nothing to "
                                    "read. Choose the folder where the platform puts its "
                                    "CSV files.")
    elif not os.path.isdir(folder):
        folder_block["known"] = False
        folder_block["sentence"] = ("The folder is not there: %s. The worker has nothing "
                                    "to read until it exists." % folder)
    else:
        folder_block["sentence"] = "Reading from %s." % folder

    # ---------------------------------------------------------------- waiting
    waiting = {"known": folder_block["known"], "sentence": "", "items": []}
    if not folder_block["known"]:
        waiting["sentence"] = folder_block["sentence"]
    else:
        pending = W.pending_files(store, folder)
        for name, full, digest in pending:
            try:
                size = os.path.getsize(full)
                age = _ago(datetime.datetime.fromtimestamp(
                    os.path.getmtime(full)).strftime("%Y-%m-%d %H:%M:%S"), now)
            except OSError:
                size, age = None, "at an unknown time"
            waiting["items"].append({"name": name, "outcome": "waiting",
                                     "size": _human_size(size), "when": age})
        if waiting["items"]:
            count = len(waiting["items"])
            waiting["sentence"] = ("1 file is waiting to be read." if count == 1 else
                                   "%d files are waiting to be read." % count)
        else:
            waiting["sentence"] = ("Nothing is waiting. Every CSV in that folder has "
                                   "already been read, or the folder is empty.")

    # ---------------------------------------------------------------- running now
    running = {"known": folder_block["known"], "sentence": "", "items": []}
    open_items = {}
    for line in log:
        if line.get("kind") == "item-start":
            open_items[line.get("name")] = line
        elif line.get("kind") == "item-end":
            open_items.pop(line.get("name"), None)
    for name, line in open_items.items():
        running["items"].append({"name": name, "outcome": "being read",
                                 "when": _ago(line.get("ts"), now)})
    if running["items"]:
        count = len(running["items"])
        running["sentence"] = ("1 file is being read right now." if count == 1 else
                               "%d files are being read right now." % count)
    else:
        running["sentence"] = "Nothing is being read at this moment."

    # ---------------------------------------------------------------- the last attempt
    last = {"known": False, "sentence": "Nothing has been attempted yet.", "items": []}
    for line in reversed(log):
        if line.get("kind") == "item-end":
            last["known"] = True
            outcome = line.get("outcome")
            if outcome == "read":
                added = line.get("records", 0) or 0
                reason = ("1 record was added" if added == 1 else
                          "%d records were added" % added)
            elif outcome == "skipped":
                reason = "it was already read before (%s)" % (line.get("reason") or "")
            else:
                reason = "%s%s" % (line.get("reason") or "it failed",
                                   " at %s" % line["error"] if line.get("error") else "")
            last["items"] = [{"name": line.get("name"), "outcome": outcome,
                              "reason": reason, "when": _ago(line.get("ts"), now)}]
            last["sentence"] = "%s %s: %s." % (line.get("name"), _ago(line.get("ts"), now),
                                               reason)
            break

    # ---------------------------------------------------------------- counts from rows
    outcomes = {"read": 0, "skipped": 0, "failed": 0}
    for line in log:
        if line.get("kind") == "item-end" and line.get("outcome") in outcomes:
            outcomes[line["outcome"]] += 1
    counts = {"waiting": len(waiting["items"]), "running": len(running["items"]),
              "read": outcomes["read"], "skipped": outcomes["skipped"],
              "failed": outcomes["failed"]}
    counts["sentence"] = ("%d waiting, %d being read, and since this log began %d read, "
                          "%d skipped, %d failed." %
                          (counts["waiting"], counts["running"], counts["read"],
                           counts["skipped"], counts["failed"]))

    return {
        "worker": worker,
        "folder": folder_block,
        "waiting": waiting,
        "running": running,
        "last": last,
        "counts": counts,
        "every_seconds": every,
        "log_path": places["log"],
        "stop_requested": os.path.exists(places["stop"]),
        "checked_at": now.strftime("%Y-%m-%d %H:%M:%S"),
    }


def _age_seconds(text, now):
    if not text:
        return None
    try:
        then = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return int((now - then).total_seconds())
