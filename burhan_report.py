"""burhan_report -- one HTML file with the numbers, the verdicts and every calculation.

No scripts, no external files, no fonts to download: it opens offline and prints.
Every number in the body of the page is a link to the calculation that produced
it, and the page's own self-check at the bottom counts them.
"""
import datetime
import html
import os

import burhan_calc as C
import burhan_ratio as R

STATE_CLASS = {
    "measured": "measured",
    "decided": "decided",
    "noise": "noise",
    "impossible": "impossible",
    "limit": "limit",
    "forecast": "forecast",
}

CSS = """
:root{--ink:#111827;--muted:#6b7280;--line:#e5e7eb;--bg:#f7f8fa;--card:#ffffff;
--green:#1f7a4d;--amber:#b45309;--blue:#1d4ed8;--grey:#6b7280;--red:#991b1b}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
 font:15px/1.65 "Segoe UI","Tahoma",system-ui,-apple-system,sans-serif}
header.top{background:#111827;color:#fff;padding:22px 28px}
header.top .brand{font-size:22px;font-weight:700;letter-spacing:.2px}
header.top .brand span{opacity:.6;font-weight:400}
header.top .meta{margin-top:6px;font-size:13px;color:#cbd5e1}
main{max-width:1040px;margin:0 auto;padding:26px 20px 60px}
h2{font-size:19px;margin:38px 0 12px;padding-bottom:7px;border-bottom:1px solid var(--line)}
h3{font-size:16px;margin:0 0 6px}
p{margin:0 0 10px}
.lede{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px}
.lede b{font-weight:600}
.banner{background:#fef2f2;border:1px solid #fecaca;color:var(--red);border-radius:10px;
 padding:12px 16px;margin:0 0 18px;font-weight:600}
.card{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--grey);
 border-radius:10px;padding:14px 16px;margin:12px 0}
.card.decided{border-left-color:var(--green)}
.card.noise{border-left-color:var(--amber)}
.card.impossible{border-left-color:var(--red)}
.card.limit{border-left-color:var(--blue)}
.card.forecast{border-left-color:var(--blue)}
.chip{display:inline-block;font-size:11px;letter-spacing:.4px;text-transform:uppercase;
 padding:2px 8px;border-radius:999px;color:#fff;background:var(--grey);margin-bottom:6px}
.decided .chip{background:var(--green)}
.noise .chip{background:var(--amber)}
.impossible .chip{background:var(--red)}
.limit .chip,.forecast .chip{background:var(--blue)}
.headline{font-weight:600;margin:2px 0 8px}
.what{color:var(--muted);font-size:14px;margin-top:8px}
.caveats{margin:8px 0 0;padding-left:18px;color:var(--muted);font-size:13.5px}
.caveats li{margin:2px 0}
table.data{width:100%;border-collapse:collapse;background:var(--card);
 border:1px solid var(--line);border-radius:10px;overflow:hidden;font-size:14px}
table.data th{text-align:left;font-weight:600;font-size:12.5px;color:var(--muted);
 text-transform:uppercase;letter-spacing:.3px;padding:9px 12px;border-bottom:1px solid var(--line)}
table.data td{padding:8px 12px;border-bottom:1px solid var(--line);vertical-align:top}
table.data tr:last-child td{border-bottom:0}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
a.n{color:inherit;text-decoration:none;border-bottom:1px dotted #9ca3af;font-variant-numeric:tabular-nums}
a.n:hover{background:#eef2ff;border-bottom-color:var(--blue)}
.cid{font:12px/1 ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted);
 background:#f3f4f6;border-radius:4px;padding:2px 6px;margin-right:8px}
details.calc{background:var(--card);border:1px solid var(--line);border-radius:9px;
 padding:10px 14px;margin:8px 0}
details.calc summary{cursor:pointer;font-weight:600}
details.calc summary b{font-variant-numeric:tabular-nums}
.formula{font:14px/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;background:#f9fafb;
 border:1px solid var(--line);border-radius:7px;padding:9px 11px;margin:10px 0 6px;
 overflow-x:auto;direction:ltr}
.sub{font:14px/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;color:#374151;
 padding:0 11px;direction:ltr;overflow-x:auto}
ol.steps{margin:10px 0 6px;padding-left:20px;font-size:13.5px}
ol.steps code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;color:#374151}
table.inputs{width:100%;border-collapse:collapse;font-size:13px;margin-top:8px}
table.inputs th{text-align:left;color:var(--muted);font-weight:600;padding:4px 8px;
 border-bottom:1px solid var(--line)}
table.inputs td{padding:4px 8px;border-bottom:1px solid #f1f2f4}
.note{color:var(--muted);font-size:13px;margin:8px 0 0}
footer{max-width:1040px;margin:0 auto;padding:0 20px 50px;color:var(--muted);font-size:13px}
.tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:999px;
 background:#eef2ff;color:#3730a3;margin-left:6px}
@media print{header.top{background:#fff;color:#000}body{background:#fff}
 details.calc{break-inside:avoid}details.calc summary{list-style:none}}
"""


def esc(text):
    return html.escape(str(text if text is not None else ""))


def record_calcs(store, book, rows, metrics):
    """One calculation per record: the values exactly as they came in, and their source.

    This is what makes a table cell a number with a provenance rather than a
    number that appeared.
    """
    ids = {}
    for row in rows:
        inputs = []
        for key in metrics:
            if key in row.get("values", {}):
                info = store.metric_info(key)
                inputs.append((info["label"], C.fmt(row["values"][key], 2),
                               row.get("source") or "no source recorded"))
        calc = C.Calc(
            "Record %s%s" % (row.get("date", ""),
                             (" · %s" % row["platform"]) if row.get("platform") else ""),
            "the values as they were entered, with the source of the record",
            inputs=inputs,
            note=row.get("note") or "",
            digits=None)
        calc.set(row.get("date", ""))
        ids[row.get("id")] = book.add(calc)
    return ids


def table_for(store, book, metric, row_ids, platform=None):
    rows = store.rows(metric, platform)
    info = store.metric_info(metric)
    unit = info["unit"]
    out = ['<table class="data"><thead><tr><th>Date</th><th>Platform</th>'
           '<th class="num">%s%s</th><th>Source</th></tr></thead><tbody>' %
           (esc(info["label"]), (" (%s)" % esc(unit)) if unit else "")]
    for row in rows:
        value = row["values"][metric]
        out.append(
            "<tr><td>%s</td><td dir=\"auto\">%s</td><td class=\"num\">%s</td>"
            "<td class=\"note\">%s</td></tr>" % (
                book.span_text(row_ids[row["id"]], esc(row.get("date", ""))),
                esc(row.get("platform") or "—"),
                book.span_text(row_ids[row["id"]], esc(C.fmt(value, 2))),
                book.span_text(row_ids[row["id"]], esc(row.get("source") or ""))))
    out.append("</tbody></table>")
    return "\n".join(out)


def card(book, title, judgment):
    cls = STATE_CLASS.get(judgment["state"], "measured")
    parts = ['<article class="card %s">' % cls]
    parts.append('<span class="chip">%s</span>' % esc(judgment["state_label"]))
    parts.append("<h3>%s</h3>" % esc(title))
    parts.append('<p class="headline">%s</p>' % judgment["headline"])
    parts.append("<p>%s</p>" % judgment["detail"])
    if judgment.get("what_would_change"):
        parts.append('<p class="what">%s</p>' % judgment["what_would_change"])
    if judgment.get("caveats"):
        parts.append('<ul class="caveats">%s</ul>' %
                     "".join("<li>%s</li>" % c for c in judgment["caveats"]))
    parts.append("</article>")
    return "\n".join(parts)


def calc_panel(calc):
    parts = ['<details class="calc" id="%s">' % calc.id]
    parts.append('<summary><span class="cid">%s</span>%s <b>%s</b></summary>' %
                 (calc.id, esc(calc.label), esc(calc.with_unit())))
    if calc.formula:
        parts.append('<div class="formula">%s</div>' % esc(calc.formula))
    if calc.substituted:
        parts.append('<div class="sub">= %s</div>' % esc(calc.substituted))
    if calc.steps:
        parts.append("<ol class=\"steps\">%s</ol>" % "".join(
            "<li>%s: <code>%s</code> = <b>%s</b></li>" % (esc(s[0]), esc(s[1]), esc(s[2]))
            for s in calc.steps))
    if calc.inputs:
        parts.append('<table class="inputs"><thead><tr><th>Input</th><th>Value</th>'
                     "<th>Where it came from</th></tr></thead><tbody>%s</tbody></table>" %
                     "".join("<tr><td>%s</td><td dir=\"auto\">%s</td><td>%s</td></tr>" %
                             (esc(i[0]), esc(i[1]), esc(i[2])) for i in calc.inputs))
    if calc.note:
        parts.append('<p class="note">%s</p>' % esc(calc.note))
    parts.append("</details>")
    return "\n".join(parts)


def build(store, book, blocks, meta):
    """blocks: [{'title','metric','row_ids','judgments':[(name, judgment)], 'lede'}]"""
    settings = store.settings()
    alpha = settings.get("alpha", 0.05)
    power = settings.get("power", 0.8)
    rows_all = store.rows()
    dates = sorted({r.get("date", "") for r in rows_all if r.get("date")})
    span = "%s to %s" % (dates[0], dates[-1]) if dates else "no records"

    parts = ["<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             "<title>Burhan — every number with its calculation</title>",
             "<style>%s</style></head><body>" % CSS]
    parts.append('<header class="top"><div class="brand">برهان <span>· Burhan</span></div>'
                 '<div class="meta">v%s · generated %s · data file %s</div></header>' %
                 (esc(meta.get("version", "")), esc(meta.get("generated", "")),
                  esc(meta.get("data_path", ""))))
    parts.append("<main>")
    if meta.get("demo"):
        parts.append('<div class="banner">Demo data. These are not his numbers. The file is '
                     "separate from his record and every record in it says so.</div>")
    alpha_id = book.make(alpha, "Significance level", "a setting, not a fact: the level he "
                         "chose for calling a difference real", digits=2)
    power_id = book.make(power, "Power", "a setting, not a fact: the chance of noticing a "
                         "real difference of the size named", digits=2)
    count_id = book.make(len(rows_all), "Records in the file", "count of records stored",
                         digits=0)
    span_id = book.make(span, "Dates covered", "first and last record date",
                        digits=None)
    parts.append('<section class="lede"><p><b>What this page is.</b> Every number below is '
                 "the result of an arithmetic step, and every number is a link: click it and "
                 "the formula, his numbers substituted into it, the intermediate steps and the "
                 "source of each input are shown. Nothing here decides from a threshold that "
                 "was picked for it.</p>"
                 "<p><b>The two conventions.</b> A statistical judgment needs a significance "
                 "level and a power. They are %s and %s here, they are settings rather than "
                 "facts, they are printed on every card that used them, and they can be "
                 "changed with <code>burhan settings</code>.</p>"
                 "<p><b>The data.</b> %s records, %s.</p></section>" %
                 (book.span(alpha_id), book.span(power_id),
                  book.span(count_id), book.span_text(span_id, esc(span))))

    for block in blocks:
        parts.append("<h2>%s</h2>" % esc(block["title"]))
        if block.get("lede"):
            parts.append("<p>%s</p>" % block["lede"])
        if block.get("table"):
            parts.append(block["table"])
        for name, judgment in block["judgments"]:
            parts.append(card(book, name, judgment))

    parts.append("<h2>Every calculation on this page</h2>")
    parts.append('<p class="note">Each one is a number that appears above. The id in the grey '
                 "box is the id the number carries.</p>")
    for calc in book.calcs:
        parts.append(calc_panel(calc))

    parts.append("<h2>What this tool does not do</h2>")
    parts.append('<ul class="caveats">'
                 "<li>It does not know what a good number is. It knows what his own numbers "
                 "can and cannot distinguish.</li>"
                 "<li>It does not read his accounts. A value is in here because he typed it or "
                 "because it came from a file whose name and hash are recorded with it.</li>"
                 "<li>It does not forecast beyond one step, and the forecast is an interval.</li>"
                 "<li>It does not weight a save above a share or a follower above a booking. "
                 "Any weighting would be a judgement, and judgements are not measurements.</li>"
                 "</ul>")
    parts.append("</main>")
    parts.append("<footer><p>Burhan v%s · <code>burhan update --check</code> looks for a newer "
                 "version · <code>burhan selftest</code> checks the tool itself.</p></footer>" %
                 esc(meta.get("version", "")))
    parts.append("</body></html>")
    return "\n".join(parts)


def write(path, content):
    directory = os.path.dirname(os.path.abspath(path))
    if directory and not os.path.isdir(directory):
        os.makedirs(directory)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return path


def open_file(path):
    """Open the report the way this machine opens files."""
    try:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606 - his own report on his own machine
        else:
            import subprocess
            import sys
            opener = "open" if sys.platform == "darwin" else "xdg-open"
            subprocess.Popen([opener, path], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def check_numbers(html_text):
    """The promise, checked: outside the calculation panels and the page furniture,
    every digit on the page sits inside a number that carries a calculation id.

    Returns (ok, offenders) where offenders are short excerpts of bare numbers.
    """
    import re
    body = html_text.split("<main>", 1)[-1].split("</main>", 1)[0]
    body = re.sub(r'<details class="calc".*?</details>', " ", body, flags=re.S)
    body = re.sub(r'<a class="n".*?</a>', " ", body, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", body)
    out = [t for t in text.split() if any(ch.isdigit() for ch in t)]
    return (len(out) == 0, out[:12])


def _old_check_numbers(html_text):
    body = html_text.split("<main>", 1)[-1].split("</main>", 1)[0]
    out = []
    depth_free = body
    # drop the calculation panels, where the arithmetic itself has digits
    while True:
        start = depth_free.find('<details class="calc"')
        if start < 0:
            break
        end = depth_free.find("</details>", start)
        if end < 0:
            break
        depth_free = depth_free[:start] + depth_free[end + len("</details>"):]
    # drop every number that carries a calculation
    cleaned = []
    i = 0
    while i < len(depth_free):
        if depth_free.startswith('<a class="n"', i):
            end = depth_free.find("</a>", i)
            if end < 0:
                break
            i = end + 4
            continue
        cleaned.append(depth_free[i])
        i += 1
    rest = "".join(cleaned)
    for token in rest.split():
        digits = "".join(ch for ch in token if ch.isdigit())
        if digits:
            out.append(token.strip()[:40])
    return (len(out) == 0, out[:12])
