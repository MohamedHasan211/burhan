"""burhan_store -- his numbers, where each one came from, and when it was read.

The file is one JSON document under data/. Every record carries its own source
line, so a number that arrived from a file, or from a platform export, can never
be mistaken for a number he typed. Nothing here reads an account or the network:
a value enters through the command line, through a CSV he exported, or from a
JSON file he already has.
"""
import datetime
import hashlib
import json
import os

DEFAULT_METRICS = {
    "reach": {"label": "Reach", "unit": "", "kind": "count"},
    "views": {"label": "Views", "unit": "", "kind": "count"},
    "likes": {"label": "Likes", "unit": "", "kind": "count"},
    "comments": {"label": "Comments", "unit": "", "kind": "count"},
    "shares": {"label": "Shares", "unit": "", "kind": "count"},
    "saves": {"label": "Saves", "unit": "", "kind": "count"},
    "followers": {"label": "Followers", "unit": "", "kind": "count"},
    "sessions": {"label": "Sessions", "unit": "", "kind": "count"},
    "bookings": {"label": "Bookings", "unit": "", "kind": "count"},
    "revenue": {"label": "Revenue", "unit": "EGP", "kind": "money"},
    "spend": {"label": "Spend", "unit": "EGP", "kind": "money"},
}

DEFAULT_SETTINGS = {"alpha": 0.05, "power": 0.8}


def home():
    """Where the data lives: BURHAN_HOME if set, otherwise next to the code."""
    return os.environ.get("BURHAN_HOME") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "data")


def data_path():
    return os.path.join(home(), "burhan.json")


def now_text():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


class Store(object):
    def __init__(self, path=None):
        self.path = path or data_path()
        self.doc = {"version": 1, "metrics": {}, "rows": [], "ingested": [],
                    "settings": dict(DEFAULT_SETTINGS)}

    # ------------------------------------------------------------ io
    def load(self):
        if os.path.isfile(self.path):
            with open(self.path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                self.doc.update(loaded)
        self.doc.setdefault("metrics", {})
        self.doc.setdefault("rows", [])
        self.doc.setdefault("ingested", [])
        self.doc.setdefault("settings", dict(DEFAULT_SETTINGS))
        return self

    def save(self):
        directory = os.path.dirname(self.path)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.doc, fh, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, self.path)
        return self.path

    # --------------------------------------------------------- metrics
    def metric_info(self, key):
        info = dict(DEFAULT_METRICS.get(key, {}))
        info.update(self.doc["metrics"].get(key, {}))
        if not info:
            info = {"label": key, "unit": "", "kind": "count"}
        info.setdefault("label", key)
        info.setdefault("unit", "")
        info.setdefault("kind", "count")
        return info

    def known_metric(self, key):
        return key in DEFAULT_METRICS or key in self.doc["metrics"]

    def define_metric(self, key, label=None, unit="", kind="count"):
        entry = self.doc["metrics"].setdefault(key, {})
        entry["label"] = label or key
        entry["unit"] = unit
        entry["kind"] = kind

    def metrics_used(self):
        used = []
        for row in self.doc["rows"]:
            for key in row.get("values", {}):
                if key not in used:
                    used.append(key)
        return used

    def label(self, key):
        return self.metric_info(key)["label"]

    # ------------------------------------------------------------ rows
    def add_row(self, date, platform, values, source=None, note=""):
        clean = {}
        for key, value in values.items():
            if value is None:
                continue
            clean[key] = float(value) if not float(value).is_integer() else int(value)
            if not self.known_metric(key):
                self.define_metric(key)
        row = {
            "id": "r%d" % (len(self.doc["rows"]) + 1),
            "date": date,
            "platform": platform or "",
            "values": clean,
            "source": source or ("typed on %s" % now_text()),
            "note": note or "",
        }
        self.doc["rows"].append(row)
        return row

    def rows(self, metric=None, platform=None):
        out = []
        for row in self.doc["rows"]:
            if metric and metric not in row.get("values", {}):
                continue
            if platform and row.get("platform") != platform:
                continue
            out.append(row)
        out.sort(key=lambda r: (r.get("date", ""), r.get("id", "")))
        return out

    def remove_row(self, row_id):
        before = len(self.doc["rows"])
        self.doc["rows"] = [r for r in self.doc["rows"] if r.get("id") != row_id]
        return len(self.doc["rows"]) < before

    def series(self, metric, platform=None):
        """[(date, value, row)] for one metric, oldest first, optionally one platform."""
        return [(r["date"], r["values"][metric], r) for r in self.rows(metric, platform)]

    def platforms(self, metric):
        """Every platform that carries this metric, in the order they first appear."""
        seen = []
        for row in self.rows(metric):
            name = row.get("platform") or ""
            if name not in seen:
                seen.append(name)
        return seen

    def values(self, metric):
        return [v for _, v, _ in self.series(metric)]

    # -------------------------------------------------------- settings
    def settings(self):
        out = dict(DEFAULT_SETTINGS)
        out.update(self.doc.get("settings") or {})
        return out

    def set_setting(self, key, value):
        self.doc["settings"][key] = value

    # ---------------------------------------------------------- import
    def mark_ingested(self, path, digest, count):
        self.doc["ingested"].append({"path": path, "sha256": digest,
                                     "rows": count, "read_at": now_text()})

    def was_ingested(self, digest):
        return any(entry.get("sha256") == digest for entry in self.doc["ingested"])

    def import_csv(self, path, platform=None, source_note=None):
        """Rows from a CSV he exported. Each row keeps the file and its hash as source."""
        import csv

        with open(path, "rb") as fh:
            raw = fh.read()
        digest = hashlib.sha256(raw).hexdigest()[:12]
        if self.was_ingested(digest):
            return {"added": 0, "skipped": "already ingested", "digest": digest}
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(text.splitlines())
        added = 0
        stamp = now_text()
        for index, line in enumerate(reader, start=2):
            date = (line.get("date") or "").strip()
            if not date:
                continue
            values = {}
            for key, value in line.items():
                if key in ("date", "platform", "note"):
                    continue
                if value is None or str(value).strip() == "":
                    continue
                try:
                    values[key.strip()] = float(str(value).replace(",", "").strip())
                except ValueError:
                    continue
            if not values:
                continue
            note = line.get("note") or ""
            source = "file %s line %d, read %s, sha256 %s" % (
                os.path.basename(path), index, stamp, digest)
            if source_note:
                source += " (%s)" % source_note
            self.add_row(date, (line.get("platform") or platform or "").strip(),
                         values, source=source, note=note)
            added += 1
        self.mark_ingested(path, digest, added)
        return {"added": added, "digest": digest, "file": os.path.basename(path)}

    def export_json(self, path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.doc, fh, ensure_ascii=False, indent=1)
        return path

    def import_json(self, path):
        with open(path, "r", encoding="utf-8") as fh:
            doc = json.load(fh)
        added = 0
        for row in doc.get("rows", []):
            self.add_row(row.get("date"), row.get("platform"), row.get("values", {}),
                         source=row.get("source") or ("imported from %s" % os.path.basename(path)),
                         note=row.get("note", ""))
            added += 1
        return added
