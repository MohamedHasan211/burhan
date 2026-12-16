#!/usr/bin/env python3
"""burhan -- judges his numbers with mathematics, and shows the arithmetic for every number.

Commands are listed by `burhan --help` and mirrored in run.bat. Nothing in this
tool decides from a threshold that was picked for it: a judgment either follows
from his own records and a stated significance level, or it says that his
records cannot decide the question and shows the arithmetic of why.
"""
import argparse
import datetime
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# The tool prints formulas, and a formula carries symbols a Windows console does not
# have in its default code page. Without this, `burhan judge` would crash on his machine
# with a UnicodeEncodeError before it showed him a single number.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

import burhan_calc as C
import burhan_doctor
import burhan_judge as J
import burhan_prob as P
import burhan_ratio as R
import burhan_report as Rep
import burhan_selftest
import burhan_store as ST
import burhan_update

VERSION = "1.1.1"

STATE_MARK = {
    "measured": "·", "decided": "+", "noise": "~",
    "impossible": "!", "limit": "i", "forecast": "?",
}


def store_for(args=None):
    path = getattr(args, "data", None) if args else None
    store = ST.Store(path).load()
    return store


def say(text=""):
    sys.stdout.write(text + "\n")


def print_judgment(book, title, judgment, show_calcs=True):
    say("")
    say("== %s  [%s] %s" % (title, STATE_MARK.get(judgment["state"], "·"),
                           judgment["state_label"]))
    say("   %s" % judgment["headline"])
    say("   %s" % judgment["detail"])
    if judgment.get("what_would_change"):
        say("   -> %s" % judgment["what_would_change"])
    for caveat in judgment.get("caveats") or []:
        say("   note: %s" % caveat)
    if show_calcs and judgment["calcs"]:
        say("   calculations:")
        for calc_id in judgment["calcs"]:
            say(book.plain(calc_id))


def print_judgments(book, pairs, show_calcs=True):
    for title, judgment in pairs:
        print_judgment(book, title, judgment, show_calcs)


def build_report(store, metrics, path, open_it=False, demo=False, ratios=True):
    book = C.Book(mode="html")
    settings = store.settings()
    alpha = settings.get("alpha", 0.05)
    power = settings.get("power", 0.8)
    blocks = []
    for metric in metrics:
        if not store.rows(metric):
            continue
        plats = J.platforms(store, metric)
        groups = [None] if len(plats) <= 1 else plats
        for platform in groups:
            rows = store.rows(metric, platform)
            if not rows:
                continue
            keys = []
            for row in rows:
                for key in row.get("values", {}):
                    if key not in keys:
                        keys.append(key)
            ids = Rep.record_calcs(store, book, rows, keys)
            judged = J.judge_metric(store, metric, book, alpha, power, platform)
            title = store.label(metric)
            if platform is not None:
                title += " · %s" % (platform or "no platform")
            blocks.append({
                "title": title,
                "metric": metric,
                "row_ids": ids,
                "table": Rep.table_for(store, book, metric, ids, platform),
                "judgments": judged["judgments"],
                "lede": "Every row below is one record, with the source it came in with. "
                        "The cards under the table are the judgments that this metric "
                        "supports on this platform alone, and each one names the numbers "
                        "it used.",
            })
        if len(plats) > 1:
            base = plats[0]
            comparisons = []
            for other in plats[1:]:
                judgment = J.compare_platforms(store, metric, other, base, book, alpha, power)
                comparisons.append(("Across platforms: %s against %s" %
                                    (other or "no platform", base or "no platform"),
                                    judgment))
            blocks.append({
                "title": "%s across platforms" % store.label(metric),
                "metric": metric,
                "row_ids": {},
                "table": "",
                "judgments": comparisons,
                "lede": "These records come from more than one platform, and the two are "
                        "different populations with different scales. Each platform is "
                        "judged on its own records above. This card compares them with each "
                        "other rather than fitting one trend through both.",
            })
    if ratios:
        for key, spec in R.RATIOS.items():
            if not store.rows(spec["den"]):
                continue
            judged = J.judge_ratio(store, key, book, alpha, power)
            blocks.append({"title": spec["label"], "metric": key, "row_ids": {},
                           "table": "", "judgments": judged["judgments"],
                           "lede": "%s, from %s and %s in the same record." %
                                   (Rep.esc(spec["formula"]),
                                    Rep.esc(" + ".join(spec["num"])), Rep.esc(spec["den"]))})
    meta = {"version": VERSION,
            "generated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "data_path": store.path, "demo": demo}
    html_text = Rep.build(store, book, blocks, meta)
    ok, offenders = Rep.check_numbers(html_text)
    if not ok:
        say("warning: %d number(s) on the page carry no calculation: %s" %
            (len(offenders), ", ".join(offenders[:5])))
    Rep.write(path, html_text)
    if open_it:
        Rep.open_file(path)
    return path, len(book)


# ------------------------------------------------------------------ commands


def cmd_add(args):
    store = store_for(args)
    values = {}
    if args.json:
        try:
            values.update({k: float(v) for k, v in json.loads(args.json).items()})
        except (ValueError, TypeError):
            say("error: --json needs an object of numbers, like {\"reach\": 2200}")
            return 1
    for item in args.set or []:
        key, _, value = item.partition("=")
        if not value:
            say("error: --set needs key=value, like --set reach=2200")
            return 1
        try:
            values[key.strip()] = float(value)
        except ValueError:
            say("error: %s is not a number" % value)
            return 1
    if not values:
        say("error: no numbers given. Use --set reach=2200, or --json '{\"reach\":2200}'")
        return 1
    date = args.date or datetime.date.today().isoformat()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        say("error: --date needs YYYY-MM-DD")
        return 1
    row = store.add_row(date, args.platform, values, note=args.note)
    store.save()
    say("added %s  %s  %s" % (row["date"], row["platform"] or "-",
                              ", ".join("%s=%s" % (k, C.fmt(v, 2))
                                        for k, v in sorted(row["values"].items()))))
    say("source recorded as: %s" % row["source"])
    say("saved to %s" % store.path)
    return 0


def cmd_list(args):
    store = store_for(args)
    rows = store.rows(args.metric, args.platform)
    if args.limit:
        rows = rows[-args.limit:]
    if not rows:
        say("no records yet. burhan add --set reach=2200")
        return 0
    keys = []
    for row in rows:
        for key in row.get("values", {}):
            if key not in keys:
                keys.append(key)
    head = "%-12s %-10s " % ("date", "platform") + " ".join("%9s" % k[:9] for k in keys)
    say(head)
    say("-" * len(head))
    for row in rows:
        cells = []
        for key in keys:
            value = row["values"].get(key)
            cells.append("%9s" % (C.fmt(value, 2) if value is not None else "-"))
        say("%-12s %-10s " % (row.get("date", ""), (row.get("platform") or "-")[:10]) +
            " ".join(cells) + "   " + (row.get("source") or "")[:60])
    say("")
    say("%d record(s) from %s" % (len(rows), store.path))
    return 0


def cmd_series(args):
    store = store_for(args)
    metrics = store.metrics_used()
    if not metrics:
        say("no records yet. burhan add --set reach=2200")
        return 0
    say("%-12s %-16s %6s  %s" % ("metric", "name", "records", "span"))
    for key in metrics:
        series = store.series(key)
        say("%-12s %-16s %6d  %s .. %s" % (key, store.label(key)[:16], len(series),
                                           series[0][0], series[-1][0]))
    usable = [k for k in R.RATIOS if store.rows(R.RATIOS[k]["den"])]
    if usable:
        say("")
        say("ratios this data can compute: %s" % ", ".join(usable))
    return 0


def cmd_show(args):
    store = store_for(args)
    book = C.Book(mode="text")
    settings = store.settings()
    series = store.series(args.metric, args.platform)
    if not series:
        say("no records for %s" % args.metric)
        return 1
    say("%s (%s)" % (store.label(args.metric), args.metric))
    for date, value, row in series:
        say("  %s  %-10s %10s   %s" % (date, (row.get("platform") or "-")[:10],
                                       C.fmt(value, 2), row.get("source", "")))
    level = J.level(store, args.metric, book, settings["alpha"], settings["power"],
                    args.platform)
    print_judgment(book, "Level", level, show_calcs=not args.brief)
    return 0


def cmd_judge(args):
    store = store_for(args)
    settings = store.settings()
    book = C.Book(mode="text")
    metrics = store.metrics_used() if args.all else (args.metric or [])
    if not metrics:
        say("choose a metric: --metric reach, or --all")
        return 1
    for metric in metrics:
        if not store.rows(metric):
            say("no records for %s" % metric)
            continue
        plats = J.platforms(store, metric)
        if args.platform is not None:
            groups = [args.platform]
        else:
            groups = [None] if len(plats) <= 1 else plats
        for platform in groups:
            say("")
            say("#" * 60)
            say("# %s" % store.label(metric) +
                ("" if platform is None else " · %s" % (platform or "no platform")))
            say("#" * 60)
            judged = J.judge_metric(store, metric, book, settings["alpha"],
                                    settings["power"], platform)
            print_judgments(book, judged["judgments"], show_calcs=not args.brief)
        if args.platform is None and len(plats) > 1:
            base = plats[0]
            for other in plats[1:]:
                judgment = J.compare_platforms(store, metric, other, base, book,
                                               settings["alpha"], settings["power"])
                say("")
                say("#" * 60)
                say("# %s across platforms: %s against %s" %
                    (store.label(metric), other or "no platform", base or "no platform"))
                say("#" * 60)
                print_judgment(book, "Across platforms", judgment, show_calcs=not args.brief)
    return 0


def cmd_trend(args):
    store = store_for(args)
    settings = store.settings()
    book = C.Book(mode="text")
    judgment = J.trend(store, args.metric, book, settings["alpha"], settings["power"],
                       args.platform)
    print_judgment(book, "Trend in %s" % store.label(args.metric), judgment,
                   show_calcs=not args.brief)
    return 0


def cmd_point(args):
    store = store_for(args)
    settings = store.settings()
    book = C.Book(mode="text")
    judgment = J.latest(store, args.metric, book, settings["alpha"], settings["power"],
                        value=args.value, platform=args.platform)
    print_judgment(book, "%s = %s against his record" % (store.label(args.metric),
                                                         C.fmt(args.value, 2)),
                   judgment, show_calcs=not args.brief)
    return 0


def cmd_compare(args):
    store = store_for(args)
    settings = store.settings()
    book = C.Book(mode="text")
    judgment = J.compare(store, args.metric, args.cut, book, settings["alpha"],
                         settings["power"], args.platform)
    print_judgment(book, "%s before and from %s" % (store.label(args.metric), args.cut),
                   judgment, show_calcs=not args.brief)
    return 0


def cmd_ratio(args):
    store = store_for(args)
    settings = store.settings()
    book = C.Book(mode="text")
    if args.key not in R.RATIOS:
        say("known ratios: %s" % ", ".join(R.RATIOS))
        return 1
    judgment = J.ratio(store, args.key, book, settings["alpha"], settings["power"])
    print_judgment(book, R.RATIOS[args.key]["label"], judgment, show_calcs=not args.brief)
    return 0


def cmd_report(args):
    store = store_for(args)
    metrics = args.metric or store.metrics_used()
    if not metrics:
        say("no records yet, so there is nothing to report. burhan add --set reach=2200")
        return 1
    path = args.out or os.path.join(os.path.dirname(store.path),
                                    "report-%s.html" % datetime.date.today().isoformat())
    written, calcs = build_report(store, metrics, path, open_it=args.open)
    say("report: %s" % written)
    say("%d calculations on the page, one per number" % calcs)
    return 0


def cmd_import(args):
    store = store_for(args)
    if args.csv:
        result = store.import_csv(args.csv, platform=args.platform)
        store.save()
        if result.get("skipped"):
            say("%s was already ingested (sha256 %s). Nothing added." %
                (result.get("file", args.csv), result["digest"]))
            return 0
        say("added %d record(s) from %s (sha256 %s)" %
            (result["added"], result["file"], result["digest"]))
        say("saved to %s" % store.path)
        return 0
    if args.json:
        added = store.import_json(args.json)
        store.save()
        say("added %d record(s) from %s" % (added, args.json))
        return 0
    say("choose --csv PATH or --json PATH")
    return 1


def cmd_ingest(args):
    store = store_for(args)
    folder = args.dir
    if not os.path.isdir(folder):
        say("no such folder: %s" % folder)
        return 1
    names = sorted(n for n in os.listdir(folder) if n.lower().endswith(".csv"))
    if not names:
        say("no CSV files in %s" % folder)
        return 0
    total = 0
    for name in names:
        result = store.import_csv(os.path.join(folder, name), platform=args.platform)
        if result.get("skipped"):
            say("  %-40s already read (sha256 %s)" % (name, result["digest"]))
        else:
            say("  %-40s %d record(s)  sha256 %s" % (name, result["added"], result["digest"]))
            total += result["added"]
    store.save()
    say("added %d record(s) in total. Each one carries its file name, line and hash." % total)
    return 0


def cmd_watch(args):
    say("watching %s every %d seconds. Ctrl-C stops it." % (args.dir, args.every))
    try:
        while True:
            store = store_for(args)
            folder = args.dir
            if os.path.isdir(folder):
                for name in sorted(os.listdir(folder)):
                    if not name.lower().endswith(".csv"):
                        continue
                    result = store.import_csv(os.path.join(folder, name),
                                              platform=args.platform)
                    if not result.get("skipped"):
                        store.save()
                        say("%s: %d record(s) read at %s" %
                            (name, result["added"], time.strftime("%H:%M:%S")))
            if args.once:
                return 0
            time.sleep(args.every)
    except KeyboardInterrupt:
        say("stopped.")
        return 0


def cmd_export(args):
    store = store_for(args)
    path = store.export_json(args.out)
    say("exported to %s" % path)
    return 0


def cmd_settings(args):
    store = store_for(args)
    if args.alpha is not None:
        if not 0.0 < args.alpha < 1.0:
            say("error: alpha is a probability between 0 and 1, like 0.05")
            return 1
        store.set_setting("alpha", args.alpha)
    if args.power is not None:
        if not 0.0 < args.power < 1.0:
            say("error: power is a probability between 0 and 1, like 0.8")
            return 1
        store.set_setting("power", args.power)
    store.save()
    settings = store.settings()
    say("alpha %s, power %s" % (settings["alpha"], settings["power"]))
    say("these are settings, not facts. A stricter alpha makes every judgment harder to reach.")
    return 0


DEMO_CSV = """date,platform,reach,likes,comments,shares,saves,followers,sessions,bookings,revenue
2026-12-01,tiktok,1820,38,5,3,9,1700,120,4,2400
2026-12-02,tiktok,1910,41,4,4,11,1706,131,5,3000
2026-12-03,facebook,1640,22,9,6,2,1712,118,3,1800
2026-12-04,tiktok,2050,46,6,5,13,1720,140,6,3600
2026-12-05,facebook,1580,19,7,4,1,1724,109,2,1200
2026-12-06,tiktok,2210,52,8,7,16,1735,152,7,4200
2026-12-07,tiktok,2180,49,5,6,14,1741,148,5,3000
2026-12-08,facebook,1710,24,11,5,3,1748,124,4,2400
2026-12-09,tiktok,2390,58,7,8,19,1760,163,8,4800
2026-12-10,tiktok,2450,61,9,9,21,1772,171,7,4200
2026-12-11,facebook,1830,27,12,6,4,1779,133,5,3000
2026-12-12,tiktok,2620,66,10,11,24,1793,182,9,5400
2026-12-13,tiktok,2700,71,9,12,26,1806,190,8,4800
2026-12-14,facebook,1900,29,13,7,5,1815,141,6,3600
"""


def cmd_demo(args):
    folder = os.path.join(ST.home(), "demo")
    if not os.path.isdir(folder):
        os.makedirs(folder)
    csv_path = os.path.join(folder, "demo-records.csv")
    with open(csv_path, "w", encoding="utf-8") as fh:
        fh.write(DEMO_CSV)
    store = ST.Store(os.path.join(folder, "demo.json")).load()
    store.doc["rows"] = []
    store.doc["ingested"] = []
    result = store.import_csv(csv_path, source_note="demo data, not his numbers")
    for row in store.doc["rows"]:
        row["source"] = "demo data generated by burhan, not his numbers"
    store.save()
    path = os.path.join(folder, "demo-report.html")
    written, calcs = build_report(store, store.metrics_used(), path,
                                  open_it=args.open, demo=True)
    say("demo report: %s" % written)
    say("%d calculations. Every record in it is labelled demo data." % calcs)
    say("his own data file is untouched: %s" % ST.data_path())
    return 0


def cmd_doctor(args):
    store = store_for(args)
    say(burhan_doctor.report(store, VERSION, check_network=not args.offline))
    return 0


def cmd_selftest(args):
    ok, passed, total, failures = burhan_selftest.run(verbose=not args.quiet)
    if not args.quiet:
        say("")
    if ok:
        say("self-test: %d of %d passed" % (passed, total))
        return 0
    say("self-test: %d of %d passed, %d failed" % (passed, total, len(failures)))
    for name, detail in failures:
        say("  FAILED %s: %s" % (name, detail))
    return 1


def cmd_update(args):
    if args.from_dir:
        found = burhan_update.check(VERSION, args.from_dir)
    else:
        found = burhan_update.check(VERSION)
    if not found.get("ok"):
        say("could not check: %s" % found.get("error"))
        say("source: %s" % found.get("base"))
        return 1
    say("installed: %s" % VERSION)
    say("available: %s  (%s)" % (found["remote"], found["base"]))
    if found.get("notes"):
        say("notes: %s" % found["notes"])
    if not found["newer"]:
        say("this is the newest version.")
        return 0
    if args.check:
        say("run `burhan update` to install it.")
        return 0
    result = burhan_update.apply(VERSION, args.from_dir)
    if not result.get("ok"):
        say("update failed: %s" % result.get("error"))
        if result.get("log"):
            say(result["log"])
        say("nothing was changed.")
        return 1
    if not result.get("changed"):
        say(result.get("message", "nothing to do"))
        return 0
    say(result["message"])
    say("old files kept in %s" % result.get("backup"))
    say("every downloaded file matched its hash and the new version passed its own self-test.")
    return 0


def cmd_ui(args):
    import burhan_ui
    burhan_ui.serve(port=args.port, data_path=args.data,
                    open_browser=not args.no_browser)
    return 0


def cmd_version(args):
    say("burhan %s" % VERSION)
    say("python %s" % sys.version.split()[0])
    return 0


# -------------------------------------------------------------------- parser


def build_parser():
    parser = argparse.ArgumentParser(
        prog="burhan",
        description="Judge his numbers with mathematics, with the arithmetic for every number.")
    parser.add_argument("--data", help="use another data file (for tests and demos)")
    subs = parser.add_subparsers(dest="command")

    p = subs.add_parser("add", help="record one day of numbers")
    p.add_argument("--date", help="YYYY-MM-DD (default today)")
    p.add_argument("--platform", default="", help="where the numbers came from")
    p.add_argument("--set", action="append", metavar="KEY=VALUE",
                   help="a number, repeatable: --set reach=2200 --set likes=40")
    p.add_argument("--json", help="several numbers at once: '{\"reach\":2200}'")
    p.add_argument("--note", default="", help="a note kept with the record")
    p.set_defaults(func=cmd_add)

    p = subs.add_parser("list", help="show the records")
    p.add_argument("--metric")
    p.add_argument("--platform")
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_list)

    p = subs.add_parser("series", help="which series exist, how long, over what span")
    p.set_defaults(func=cmd_series)

    p = subs.add_parser("show", help="one series with its sources and its level")
    p.add_argument("--metric", required=True)
    p.add_argument("--platform", help="only this platform's records")
    p.add_argument("--brief", action="store_true", help="hide the calculation blocks")
    p.set_defaults(func=cmd_show)

    p = subs.add_parser("judge", help="every judgment a metric supports")
    p.add_argument("--metric", action="append")
    p.add_argument("--platform", help="only this platform's records")
    p.add_argument("--all", action="store_true")
    p.add_argument("--brief", action="store_true")
    p.set_defaults(func=cmd_judge)

    p = subs.add_parser("trend", help="is there a direction")
    p.add_argument("--metric", required=True)
    p.add_argument("--platform", help="only this platform's records")
    p.add_argument("--brief", action="store_true")
    p.set_defaults(func=cmd_trend)

    p = subs.add_parser("point", help="is this value outside his own record")
    p.add_argument("--metric", required=True)
    p.add_argument("--platform", help="only this platform's records")
    p.add_argument("--value", type=float, required=True)
    p.add_argument("--brief", action="store_true")
    p.set_defaults(func=cmd_point)

    p = subs.add_parser("compare", help="before and after a date")
    p.add_argument("--metric", required=True)
    p.add_argument("--platform", help="only this platform's records")
    p.add_argument("--cut", required=True, help="YYYY-MM-DD: the first day of the second side")
    p.add_argument("--brief", action="store_true")
    p.set_defaults(func=cmd_compare)

    p = subs.add_parser("ratio", help="a rate, pooled, with its interval")
    p.add_argument("--key", required=True, help="one of: " + ", ".join(R.RATIOS))
    p.add_argument("--brief", action="store_true")
    p.set_defaults(func=cmd_ratio)

    p = subs.add_parser("report", help="one HTML file with everything")
    p.add_argument("--metric", action="append")
    p.add_argument("--out")
    p.add_argument("--open", action="store_true")
    p.set_defaults(func=cmd_report)

    p = subs.add_parser("import", help="records from a CSV or a JSON file")
    p.add_argument("--csv")
    p.add_argument("--json")
    p.add_argument("--platform")
    p.set_defaults(func=cmd_import)

    p = subs.add_parser("ingest", help="read every CSV in a folder, once each")
    p.add_argument("--dir", required=True)
    p.add_argument("--platform")
    p.set_defaults(func=cmd_ingest)

    p = subs.add_parser("watch", help="keep reading a folder as files arrive")
    p.add_argument("--dir", required=True)
    p.add_argument("--every", type=int, default=60)
    p.add_argument("--platform")
    p.add_argument("--once", action="store_true")
    p.set_defaults(func=cmd_watch)

    p = subs.add_parser("export", help="write the whole data file somewhere")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_export)

    p = subs.add_parser("settings", help="the two conventions, alpha and power")
    p.add_argument("--alpha", type=float)
    p.add_argument("--power", type=float)
    p.set_defaults(func=cmd_settings)

    p = subs.add_parser("demo", help="a labelled demo, kept apart from his record")
    p.add_argument("--open", action="store_true")
    p.set_defaults(func=cmd_demo)

    p = subs.add_parser("doctor", help="what this machine has")
    p.add_argument("--offline", action="store_true")
    p.set_defaults(func=cmd_doctor)

    p = subs.add_parser("selftest", help="check the tool itself")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_selftest)

    p = subs.add_parser("update", help="check for a newer version, and install it")
    p.add_argument("--check", action="store_true", help="only look")
    p.add_argument("--from", dest="from_dir", help="update from a folder instead of the network")
    p.set_defaults(func=cmd_update)

    p = subs.add_parser("ui", help="open the window: numbers in, judgments out")
    p.add_argument("--port", type=int, help="the port to listen on (default: any free one)")
    p.add_argument("--no-browser", action="store_true", help="do not open the page")
    p.set_defaults(func=cmd_ui)

    p = subs.add_parser("version", help="which version this is")
    p.set_defaults(func=cmd_version)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
