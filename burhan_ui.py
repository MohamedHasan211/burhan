"""burhan_ui -- the same judgments, on a page he can click.

The command line stays; this is the window. It runs a small server on this
machine only, serves one page, and calls exactly the same modules the commands
call: burhan_judge decides, burhan_calc carries each number's arithmetic,
burhan_store holds the records. Nothing here re-implements a judgment, so a
number on the page and the same number in the terminal cannot disagree.

It binds to 127.0.0.1, it needs a token that is generated at every start, and it
closes itself after an idle hour so a forgotten window does not sit there
running.
"""
import argparse
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import burhan_calc as C
import burhan_judge as J
import burhan_ratio as R
import burhan_report as Rep
import burhan_store as ST
import burhan_update as U

IDLE_SECONDS = 60 * 60
UI_PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "burhan_ui.html")


def tool_version():
    import burhan
    return burhan.VERSION


class App(object):
    """The state the page talks to: his records, the judgments, and the report."""

    def __init__(self, token, data_path=None):
        self.token = token
        self.data_path = data_path
        self.lock = threading.Lock()
        self.store = ST.Store(data_path).load()
        self.last_hit = time.time()
        self.report_path = None

    # ------------------------------------------------------------ helpers
    def _reload(self):
        self.store = ST.Store(self.data_path).load()
        return self.store

    def touch(self):
        self.last_hit = time.time()

    # -------------------------------------------------------------- state
    def state(self):
        store = self._reload()
        used = store.metrics_used()
        ordered = [key for key in ST.DEFAULT_METRICS if key in used]
        ordered += [key for key in used if key not in ordered]
        metrics = []
        for key in ordered or list(ST.DEFAULT_METRICS):
            info = store.metric_info(key)
            metrics.append({
                "key": key,
                "label": info["label"],
                "unit": info["unit"],
                "count": len(store.series(key)),
                "platforms": store.platforms(key),
            })
        records = [{
            "id": row.get("id"),
            "date": row.get("date", ""),
            "platform": row.get("platform", ""),
            "values": row.get("values", {}),
            "source": row.get("source", ""),
            "note": row.get("note", ""),
        } for row in store.rows()]
        platforms = []
        for row in store.rows():
            name = row.get("platform") or ""
            if name not in platforms:
                platforms.append(name)
        return {
            "version": tool_version(),
            "data_path": store.path,
            "settings": store.settings(),
            "metrics": metrics,
            "platforms": platforms,
            "records": records,
            "ratios": list(R.RATIOS),
            "labels": {key: store.metric_info(key)["label"] for key in
                       list(ST.DEFAULT_METRICS) + store.metrics_used()},
            "units": {key: store.metric_info(key)["unit"] for key in
                      list(ST.DEFAULT_METRICS) + store.metrics_used()},
            "ingested": store.doc.get("ingested", []),
        }

    # --------------------------------------------------------------- write
    def add(self, payload):
        store = self._reload()
        values = {}
        for key, value in (payload.get("values") or {}).items():
            if not isinstance(key, str) or len(key) > 60:
                raise ValueError("a metric name has to be a short word or phrase")
            if value is None or value == "":
                continue
            try:
                values[key] = float(value)
            except (TypeError, ValueError):
                raise ValueError("%s is not a number" % key)
        if not values:
            raise ValueError("no numbers given")
        date = (payload.get("date") or "").strip()
        import datetime
        if not date:
            date = datetime.date.today().isoformat()
        try:
            datetime.date.fromisoformat(date)
        except ValueError:
            raise ValueError("the date has to be YYYY-MM-DD")
        row = store.add_row(date, (payload.get("platform") or "").strip(), values,
                            note=(payload.get("note") or "").strip())
        store.save()
        return {"ok": True, "row": row}

    def delete(self, payload):
        store = self._reload()
        removed = store.remove_row(payload.get("id"))
        store.save()
        return {"ok": removed}

    def settings(self, payload):
        store = self._reload()
        if payload.get("alpha") is not None:
            alpha = float(payload["alpha"])
            if not 0.0 < alpha < 1.0:
                raise ValueError("alpha has to be between 0 and 1, like 0.05")
            store.set_setting("alpha", alpha)
        if payload.get("power") is not None:
            power = float(payload["power"])
            if not 0.0 < power < 1.0:
                raise ValueError("power has to be between 0 and 1, like 0.8")
            store.set_setting("power", power)
        store.save()
        return {"ok": True, "settings": store.settings()}

    def import_csv(self, payload):
        store = self._reload()
        text = payload.get("csv") or ""
        if not text.strip():
            raise ValueError("nothing to read")
        folder = os.path.join(os.path.dirname(store.path), "imports")
        if not os.path.isdir(folder):
            os.makedirs(folder)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = os.path.join(folder, "pasted-%s.csv" % stamp)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        result = store.import_csv(path, platform=payload.get("platform"))
        store.save()
        result["path"] = path
        return result

    # -------------------------------------------------------------- judge
    def judge(self, metric, platform):
        """Judgments for one metric, and never a line drawn through two platforms.

        Reach on TikTok and reach on Facebook are two populations. When he has not
        picked a platform, the answer is one group of cards per platform, each on its
        own records, plus comparisons between them. A pooled trend is not offered,
        because it would be a trend of neither.
        """
        store = self._reload()
        settings = store.settings()
        alpha = settings.get("alpha", 0.05)
        power = settings.get("power", 0.8)
        if metric not in store.metrics_used() and metric not in ST.DEFAULT_METRICS:
            raise ValueError("no such metric: %s" % metric)
        if not store.rows(metric):
            return {"label": store.label(metric), "groups": [], "comparisons": [],
                    "calcs": {}, "empty": True}
        book = C.Book(mode="html")
        platforms = store.platforms(metric)
        if platform is not None:
            targets = [platform]
        elif len(platforms) == 1:
            targets = platforms
        else:
            targets = platforms
        groups = []
        for target in targets:
            judged = J.judge_metric(store, metric, book, alpha, power, target)
            groups.append({
                "platform": target,
                "label": store.label(metric) + (" · %s" % (target or "no platform")),
                "cards": [self._card(title, judgment)
                          for title, judgment in judged["judgments"]],
            })
        comparisons = []
        if platform is None and len(platforms) > 1:
            base = platforms[0]
            for other in platforms[1:]:
                judgment = J.compare_platforms(store, metric, other, base, book, alpha, power)
                comparisons.append(self._card(
                    "Across platforms: %s against %s" % (other or "no platform",
                                                         base or "no platform"),
                    judgment))
        calcs = {calc["id"]: calc for calc in book.as_list()}
        return {"label": store.label(metric), "groups": groups,
                "comparisons": comparisons, "calcs": calcs,
                "platform": platform, "platforms": platforms}

    @staticmethod
    def _card(title, judgment):
        return {
            "title": title,
            "state": judgment["state"],
            "state_label": judgment["state_label"],
            "headline": judgment["headline"],
            "detail": judgment["detail"],
            "caveats": judgment["caveats"],
            "what": judgment["what_would_change"],
            "calcs": judgment["calcs"],
        }

    # ------------------------------------------------------------- worker
    def worker(self):
        """What the background worker is doing, derived from its log and the folder."""
        import burhan_status
        return burhan_status.describe(self._reload())

    def worker_start(self, payload):
        store = self._reload()
        folder = str((payload or {}).get("folder") or "").strip()
        if folder:
            if not os.path.isdir(folder):
                raise ValueError("that folder is not there: %s" % folder)
            store.set_setting("watch_folder", folder)
            store.save()
        import burhan_worker
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "burhan_worker.py")
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000  # no console window
        subprocess.Popen([sys.executable, script, "--supervise"], **kwargs)
        return {"ok": True}

    def worker_stop(self, payload=None):
        import burhan_worker
        places = burhan_worker.paths(self._reload())
        with open(places["stop"], "w", encoding="utf-8") as fh:
            fh.write("stop\n")
        return {"ok": True}

    # ------------------------------------------------------------- report
    def report(self):
        import burhan
        store = self._reload()
        metrics = store.metrics_used()
        if not metrics:
            raise ValueError("no records yet")
        path = os.path.join(os.path.dirname(store.path), "report.html")
        book = C.Book(mode="html")
        settings = store.settings()
        blocks = []
        for metric in metrics:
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
                judged = J.judge_metric(store, metric, book, settings["alpha"],
                                        settings["power"], platform)
                title = store.label(metric)
                if platform is not None:
                    title += " · %s" % (platform or "no platform")
                blocks.append({"title": title, "metric": metric, "row_ids": ids,
                               "table": Rep.table_for(store, book, metric, ids, platform),
                               "judgments": judged["judgments"], "lede": ""})
            if len(plats) > 1:
                comparisons = []
                for other in plats[1:]:
                    comparisons.append(("Across platforms: %s against %s" %
                                        (other or "no platform",
                                         plats[0] or "no platform"),
                                        J.compare_platforms(store, metric, other, plats[0],
                                                            book, settings["alpha"],
                                                            settings["power"])))
                blocks.append({"title": "%s across platforms" % store.label(metric),
                               "metric": metric, "row_ids": {}, "table": "",
                               "judgments": comparisons,
                               "lede": "These records come from more than one platform, "
                                       "and the two are different populations with "
                                       "different scales."})
        # The rates are part of what the tool is for, and this report is the one he
        # reaches from the window. A ratio is computed only when every part of it is in
        # the same record, so a record with no revenue simply has no revenue ratio: it is
        # never shown as zero and never asked for.
        for key, spec in R.RATIOS.items():
            if not store.rows(spec["den"]):
                continue
            judged = J.judge_ratio(store, key, book, settings["alpha"], settings["power"])
            blocks.append({"title": spec["label"], "metric": key, "row_ids": {},
                           "table": "", "judgments": judged["judgments"],
                           "lede": "%s, from %s and %s in the same record." %
                                   (Rep.esc(spec["formula"]),
                                    Rep.esc(" + ".join(spec["num"])), Rep.esc(spec["den"]))})
        meta = {"version": burhan.VERSION,
                "generated": time.strftime("%Y-%m-%d %H:%M"),
                "data_path": store.path, "demo": False}
        html_text = Rep.build(store, book, blocks, meta)
        Rep.write(path, html_text)
        self.report_path = path
        return {"ok": True, "path": path, "calcs": len(book)}

    def update(self, payload):
        import burhan
        if payload.get("apply"):
            return U.apply(burhan.VERSION)
        return U.check(burhan.VERSION)

    def quit(self):
        threading.Thread(target=self.server.shutdown, daemon=True).start()
        return {"ok": True}


class Handler(BaseHTTPRequestHandler):
    server_version = "burhan-ui"

    def log_message(self, *args):
        pass

    # ------------------------------------------------------------- plumbing
    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else str(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status, obj):
        self._send(status, json.dumps(obj, ensure_ascii=False))

    def _authorised(self, query):
        app = self.server.app
        # A local server that answers to any Host name can be reached by a page that
        # points its own name at 127.0.0.1. Only the two names this window is opened
        # under are answered.
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost", "[::1]"):
            return False
        token = (query.get("k") or [None])[0]
        origin = self.headers.get("Origin")
        if origin and origin not in ("http://127.0.0.1:%d" % self.server.server_address[1],
                                     "http://localhost:%d" % self.server.server_address[1]):
            return False
        return token == app.token

    MAX_BODY = 2 * 1024 * 1024

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        if length > self.MAX_BODY:
            self.close_connection = True
            raise ValueError("that request is too large: %d bytes, the limit is %d"
                             % (length, self.MAX_BODY))
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ValueError("the request body was not JSON")

    # ----------------------------------------------------------------- verbs
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        app = self.server.app
        if not self._authorised(query):
            return self._json(403, {"error": "this request did not come from the page "
                                             "that opened this window"})
        app.touch()
        if parsed.path in ("/", "/index.html"):
            page = UI_PAGE
            if not os.path.isfile(page):
                return self._send(500, "the page is missing from the ui folder",
                                  "text/plain; charset=utf-8")
            with open(page, "rb") as fh:
                return self._send(200, fh.read(), "text/html; charset=utf-8")
        if parsed.path == "/api/state":
            return self._json(200, app.state())
        if parsed.path == "/api/worker":
            return self._json(200, app.worker())
        if parsed.path == "/api/judge":
            metric = (query.get("metric") or [""])[0]
            platform = (query.get("platform") or [None])[0]
            if platform == "":
                platform = None
            try:
                return self._json(200, app.judge(metric, platform))
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
        if parsed.path == "/report":
            if not app.report_path or not os.path.isfile(app.report_path):
                return self._send(404, "no report yet", "text/plain; charset=utf-8")
            with open(app.report_path, "rb") as fh:
                return self._send(200, fh.read(), "text/html; charset=utf-8")
        return self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        app = self.server.app
        if not self._authorised(query):
            return self._json(403, {"error": "this request did not come from the page "
                                             "that opened this window"})
        app.touch()
        try:
            payload = self._body()
        except ValueError as exc:
            return self._json(400, {"error": str(exc)})
        routes = {
            "/api/add": app.add,
            "/api/delete": app.delete,
            "/api/settings": app.settings,
            "/api/import": app.import_csv,
            "/api/report": lambda body: app.report(),
            "/api/update": app.update,
            "/api/quit": lambda body: app.quit(),
            "/api/worker/start": app.worker_start,
            "/api/worker/stop": app.worker_stop,
        }
        handler = routes.get(parsed.path)
        if not handler:
            return self._send(404, "not found", "text/plain; charset=utf-8")
        try:
            with app.lock:
                return self._json(200, handler(payload))
        except ValueError as exc:
            return self._json(400, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001 - the page shows what went wrong
            return self._json(500, {"error": "%s: %s" % (type(exc).__name__, exc)})


def make_server(port=None, data_path=None):
    """The server and the one URL that carries its token. The tests use this too."""
    token = secrets.token_urlsafe(16)
    app = App(token, data_path)
    port = port or int(os.environ.get("BURHAN_UI_PORT") or 0)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.app = app
    app.server = httpd
    url = "http://127.0.0.1:%d/?k=%s" % (httpd.server_address[1], token)
    return httpd, url


def serve(port=None, data_path=None, open_browser=True, quiet=False):
    """Start the window's server and open the page. Returns the server object."""
    httpd, url = make_server(port, data_path)
    app = httpd.app

    def idle_watch():
        while True:
            time.sleep(30)
            if time.time() - app.last_hit > IDLE_SECONDS:
                httpd.shutdown()
                return

    threading.Thread(target=idle_watch, daemon=True).start()
    log_path = os.environ.get("BURHAN_UI_LOG")
    if log_path:
        try:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(url + "\n")
                fh.flush()
        except OSError:
            pass
    if not quiet:
        print("Burhan is open at %s" % url)
        print("Data file: %s" % app.store.path)
        print("Close the window with its Quit button, or press Ctrl-C here.")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return httpd


def main(argv=None):
    parser = argparse.ArgumentParser(prog="burhan-ui")
    parser.add_argument("--port", type=int)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--data")
    args = parser.parse_args(argv)
    try:
        serve(args.port, args.data, open_browser=not args.no_browser)
    except Exception:
        # pythonw has no console, so a crash here would otherwise leave nothing behind.
        # Write the traceback where the launcher's log can point at it, then fail loudly.
        import traceback
        import tempfile
        path = os.environ.get("BURHAN_START_LOG") or os.path.join(
            tempfile.gettempdir(), "burhan-startup-error.txt")
        try:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write("\n--- the window failed to start ---\n")
                fh.write(traceback.format_exc())
        except OSError:
            pass
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
