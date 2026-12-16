"""burhan_doctor -- what this machine has, and what the tool will do with it."""
import os
import platform

import burhan_update


def report(store, version, check_network=True):
    lines = []
    lines.append("Python %s on %s" % (platform.python_version(), platform.system() or "?"))
    lines.append("tool folder: %s" % os.path.dirname(os.path.abspath(__file__)))
    lines.append("data file: %s" % store.path)
    rows = store.rows()
    lines.append("records: %d" % len(rows))
    metrics = store.metrics_used()
    lines.append("metrics in use: %s" % (", ".join(metrics) if metrics else "none yet"))
    ingested = store.doc.get("ingested") or []
    lines.append("files ingested: %d" % len(ingested))
    if ingested:
        last = ingested[-1]
        lines.append("  last: %s (%s records, read %s)" %
                     (os.path.basename(last.get("path", "?")), last.get("rows", "?"),
                      last.get("read_at", "?")))
    settings = store.settings()
    lines.append("alpha %s, power %s (both settings, both changeable)" %
                 (settings.get("alpha"), settings.get("power")))
    lines.append("version: %s" % version)
    lines.append("update source: %s" % burhan_update.base())
    if check_network:
        found = burhan_update.check(version)
        if not found.get("ok"):
            lines.append("update check: could not reach it (%s)" % found.get("error"))
        elif found.get("newer"):
            lines.append("update check: version %s is available" % found.get("remote"))
        else:
            lines.append("update check: newest is %s, this is %s" %
                         (found.get("remote"), version))
    return "\n".join(lines)
