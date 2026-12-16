"""burhan_judge -- the verdicts, each one derived from the numbers and nothing else.

A judgment never says good or bad. It says one of six things, and each has a
meaning that is arithmetic rather than taste:

  measured    a description of the data, no claim in it
  decided     the test reaches the significance level printed on the card
  noise       the difference is inside what the data's own spread allows
  impossible  with this many records no test of this kind can reach that level,
              and the arithmetic that makes it impossible is on the card
  limit       what this much data could detect, so he knows what it cannot
  forecast    an interval for the next record, never a single number

The two conventions a test needs -- alpha and power -- are created as
calculations of their own, printed on every card that used them, and can be
changed. Every number in a sentence is one of those calculations, which is what
lets the report check that no bare number reached the page.
"""
import datetime
import html
import math

import burhan_calc as C
import burhan_prob as P
import burhan_ratio as R
import burhan_stats as S
import burhan_trend as T

STATES = {
    "measured": "measured",
    "decided": "decided",
    "noise": "inside the noise",
    "impossible": "impossible with this data",
    "limit": "limit of this data",
    "forecast": "forecast, not a promise",
}


class View(object):
    """One metric on one platform, or on all of them when platform is None.

    Reach on TikTok and reach on Facebook are two populations with two scales.
    A slope through the mixture is a trend of neither, so every judgment is made
    on a single platform's own records unless the caller asks for the mixture on
    purpose.
    """

    def __init__(self, store, metric, platform=None):
        self.store = store
        self.metric = metric
        self.platform = platform

    def series(self):
        return self.store.series(self.metric, self.platform)

    def rows(self):
        return self.store.rows(self.metric, self.platform)

    def label(self):
        base = self.store.label(self.metric)
        if self.platform is None:
            return html.escape(base)
        if self.platform == "":
            return html.escape("%s · no platform" % base)
        return html.escape("%s · %s" % (base, self.platform))

    def info(self):
        return self.store.metric_info(self.metric)


def platforms(store, metric):
    """The platforms that carry this metric, with an empty string for 'no platform'."""
    return store.platforms(metric)


def label_of(store, metric):
    """The metric's name, escaped: a metric key he defined can be any text he typed."""
    return html.escape(store.label(metric))


def parse_date(text):
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def x_axis(rows):
    """Days since the first record when the dates are real dates, else the record number."""
    dates = [parse_date(r.get("date")) for r in rows]
    if all(d is not None for d in dates) and len(dates) > 1:
        base = dates[0]
        return [float((d - base).days) for d in dates], "per day", \
               "days since the first record"
    return [float(i) for i in range(len(rows))], "per record", "the record number"


def slope_digits(value):
    """How many decimals a slope carries, decided once and used for the estimate and
    for both ends of its interval, so the interval never reads as the more precise one."""
    magnitude = abs(float(value)) if value is not None else 0.0
    if magnitude == 0.0:
        return 2
    if magnitude < 0.01:
        return 5
    if magnitude < 1.0:
        return 4
    return 2


def p_text(p):
    """A p value as it should be read: never as a bare zero."""
    if p is None:
        return "n/a"
    if p <= 0.0:
        return "below 1e-15"
    if p < 0.0001:
        return "%.2e" % p
    return "%.4f" % p


def conventions(book, alpha, power):
    """The two settings, as calculations, created once per run."""
    cached = getattr(book, "_conventions", None)
    if cached:
        return cached
    alpha_id = book.make(
        alpha, "Significance level (alpha)",
        "a setting he chose, not a fact: below this p a difference is called real",
        digits=2,
        note="Nothing in the mathematics says it must be this. A stricter level makes the "
             "tool harder to convince; a looser one makes it easier.")
    power_id = book.make(
        power, "Power",
        "a setting he chose, not a fact: the chance of noticing a real difference of the "
        "size named", digits=2,
        note="Used only where the card asks how much data would be needed.")
    book._conventions = (alpha_id, power_id)
    return book._conventions


def count_calc(book, n, label="Records used"):
    return book.make(n, label, "count of records the card used", digits=0)


def alpha_note(book, alpha, power):
    alpha_id, _ = conventions(book, alpha, power)
    return ("alpha = %s. It is a level he chose, not a law: a p below it means a "
            "difference this large would come up by chance less often than that level "
            "allows, if nothing had changed." % book.span(alpha_id))


def power_note(book, alpha, power):
    _, power_id = conventions(book, alpha, power)
    return ("power = %s. It is the chance of noticing a real difference of the size named, "
            "if that difference is really there." % book.span(power_id))


def _state(state, headline, detail, calcs, caveats=None, what=None):
    return {"state": state, "state_label": STATES.get(state, state),
            "headline": headline, "detail": detail, "calcs": list(calcs),
            "caveats": list(caveats or []), "what_would_change": what or ""}


# ------------------------------------------------------------------ level


def level(store, metric, book, alpha, power, platform=None):
    view = View(store, metric, platform)
    series = view.series()
    values = [v for _, v, _ in series]
    n = len(values)
    label = label_of(store, metric)
    if n == 0:
        return _state("impossible", "No records for %s yet." % label,
                      "Nothing can be said about a series with no numbers in it.", [])
    info = view.info()
    n_id = count_calc(book, n)
    mean_id = book.make(
        S.mean(values), "%s: mean" % label, "x̄ = Σx_i / n",
        substituted="%s / %s" % (C.fmt(sum(values), 2), book.text(n_id)),
        digits=2, unit=info["unit"])
    median_id = book.make(
        S.median(values), "%s: median" % label,
        "median = the middle value of the sorted series",
        substituted="middle of %s values" % book.text(n_id), digits=2, unit=info["unit"])
    calcs = [n_id, mean_id, median_id]
    sd_id = cv_id = None
    if n >= 2:
        sd_id = book.make(
            S.sd(values), "%s: standard deviation" % label,
            "s = sqrt( Σ(x_i - x̄)² / (n-1) )",
            substituted="sqrt( Σ(x_i - %s)² / %s )" % (C.fmt(S.mean(values), 2),
                                                       C.fmt(n - 1, 0)),
            digits=2, unit=info["unit"],
            note="Divided by n-1 because these records are a sample of his posting, not "
                 "his whole history.")
        calcs.append(sd_id)
        if S.mean(values):
            cv_id = book.make(
                S.cv(values), "%s: coefficient of variation" % label, "CV = s / x̄",
                substituted="%s / %s" % (C.fmt(S.sd(values), 2), C.fmt(S.mean(values), 2)),
                digits=3,
                note="The spread as a fraction of the level: how far a typical record "
                     "wanders from the average, in units of the average itself.")
            calcs.append(cv_id)
    detail = ("The mean is %s and the median is %s; when they sit far apart the mean is "
              "being pulled by the extreme records." %
              (book.span(mean_id), book.span(median_id)))
    if cv_id:
        detail += (" A coefficient of variation of %s means a record typically lands that "
                   "far from the average as a fraction of it." % book.span(cv_id))
    return _state("measured", "%s over %s records." % (label, book.span(n_id)), detail, calcs)


# ------------------------------------------------------------------ trend


def trend(store, metric, book, alpha, power, platform=None):
    view = View(store, metric, platform)
    series = view.series()
    values = [v for _, v, _ in series]
    n = len(values)
    label = label_of(store, metric)
    info = view.info()
    if n < 3:
        n_id = count_calc(book, n, "Records available")
        need_id = book.make(3, "Records a trend test needs",
                            "two points always fit a line exactly, so two points leave "
                            "nothing to test", digits=0)
        return _state(
            "impossible", "No trend can be tested from %s records." % book.span(n_id),
            "A straight line through two points fits them exactly, so two points leave "
            "nothing to test. %s is the first count with any room left for error." %
            book.span(need_id), [n_id, need_id],
            caveats=[alpha_note(book, alpha, power)])
    xs, unit, axis_note = x_axis(view.rows())
    mk = T.mann_kendall(values)
    sen = T.theil_sen(xs, values)
    fit = T.ols(xs, values)
    p_used = mk["exact_p"] if mk["exact_p"] is not None else mk["p"]
    p_kind = ("an exact count of every arrangement of these records"
              if mk["exact_p"] is not None else "the normal approximation")
    n_id = count_calc(book, n)
    pairs_id = book.make(n * (n - 1) // 2, "Pairs compared", "n(n-1)/2", digits=0)

    s_id = book.make(
        mk["s"], "Trend statistic S", "S = Σ over every pair of sign(x_later - x_earlier)",
        substituted="summed over %s pairs" % book.text(pairs_id), digits=0,
        note="Each pair contributes +1 when the later record is higher, -1 when lower, 0 "
             "when equal. S is how lopsided the series is.")
    var_id = book.make(
        mk["var"], "Variance of S", "var(S) = n(n-1)(2n+5)/18 - Σ t(t-1)(2t+5)/18",
        substituted="computed from %s records with the tie correction" % book.text(n_id),
        digits=3, note="The second term only matters when records repeat a value exactly.")
    z_id = book.make(
        mk["z"], "z for the trend", "z = (S - sign(S)) / sqrt(var(S))",
        substituted="(%s - %s) / sqrt(%s)" % (
            C.fmt(mk["s"], 0),
            "1" if mk["s"] > 0 else ("-1" if mk["s"] < 0 else "0"),
            C.fmt(mk["var"], 3)),
        digits=3, note="The subtraction of one is the continuity correction: S moves in "
                       "whole steps, so the test steps back half a step before measuring.")
    p_id = book.make(
        p_text(p_used), "p for the trend",
        "p = 2 · (1 - Φ(|z|))" if mk["exact_p"] is None
        else "p = the share of all arrangements whose |S| is at least this large",
        substituted=p_text(p_used), digits=4,
        note="Mann-Kendall tests for a direction without assuming the trend is a straight "
             "line. Here it was computed by %s." % p_kind)
    slope_dp = slope_digits(sen["slope"])
    slope_id = book.make(
        sen["slope"], "Slope (Theil-Sen)",
        "slope = median over all pairs of (x_later - x_earlier) / (t_later - t_earlier)",
        substituted="the median of %s pairwise slopes" % book.text(pairs_id),
        digits=slope_dp, fixed=True,
        unit="%s %s" % (info["unit"], unit) if info["unit"] else unit,
        note="The median of every pairwise slope: one wild record cannot drag it the way "
             "it drags a least-squares line.")
    calcs = [n_id, pairs_id, s_id, var_id, z_id, p_id, slope_id]
    low_id = high_id = None
    if sen.get("low") is not None:
        c_id = book.make(1.96 * math.sqrt(mk["var"]), "Sen's interval reach",
                         "C = z(0.975) · sqrt(var(S))", digits=2)
        low_id = book.make(sen["low"], "Slope: lower end", "Sen's interval",
                           substituted="the pairwise slope C/2 places from the bottom",
                           digits=slope_dp, fixed=True,
                           unit="%s %s" % (info["unit"], unit) if info["unit"] else unit)
        high_id = book.make(sen["high"], "Slope: upper end", "Sen's interval",
                            substituted="the pairwise slope C/2 places from the top",
                            digits=slope_dp, fixed=True,
                            unit="%s %s" % (info["unit"], unit) if info["unit"] else unit)
        calcs += [c_id, low_id, high_id]
    r2_id = book.make(
        fit["r2"], "R² of the straight line", "R² = 1 - SSE/SST",
        substituted="1 - %s/%s" % (C.fmt(fit["sse"], 2), C.fmt(fit["sst"], 2)), digits=3,
        note="How much of the movement a straight line explains. It is not a verdict: a "
             "bend, a step or one spike can leave R² low while the direction is real.")
    calcs.append(r2_id)

    # Precedence, and it is a rule rather than an accident: when the smallest p this many
    # records can reach is at or above alpha, the verdict is "impossible", never "inside
    # the noise". Inside the noise says the test looked and found nothing. Impossible says
    # it could not have found anything. Only one of those is true here.
    floor = None
    floor_id = None
    if mk["exact_p"] is not None:
        floor = 2.0 / float(math.factorial(n))
        floor_id = book.make(
            floor, "Smallest p any arrangement can reach",
            "p_min = 2 / n!", substituted="2 / %s" % C.fmt(math.factorial(n), 0), digits=4,
            note="Only the two perfectly ordered arrangements (all up, all down) are that "
                 "extreme, so no numbers of this length can produce a smaller p.")
    if floor is not None and floor >= alpha:
        return _state(
            "impossible",
            "%s records cannot decide a trend at alpha %s." %
            (book.span(n_id), book.span(conventions(book, alpha, power)[0])),
            "The smallest two-sided p any arrangement of these records can produce is %s, "
            "and that is above his alpha. This is a property of how many records there are, "
            "not of his numbers: no values of this length could pass, so this card is not "
            "saying the series is flat." % book.span(floor_id),
            calcs + [floor_id],
            caveats=[alpha_note(book, alpha, power)])

    if p_used < alpha:
        state = "decided"
        headline = "A direction the test can separate from noise."
        detail = ("Across %s records, Mann-Kendall gives p = %s against alpha %s, and the "
                  "Theil-Sen slope is %s." %
                  (book.span(n_id), book.span(p_id),
                   book.span(conventions(book, alpha, power)[0]), book.span(slope_id)))
        if low_id:
            if book.value(low_id) == book.value(high_id):
                detail += (" Both ends of that interval are the same number: his records "
                           "fall on one line exactly, so the spread it is built from is "
                           "zero. That is a property of these numbers, not evidence that "
                           "the next record will land on the line.")
            else:
                detail += (" The interval for that slope runs from %s to %s." %
                           (book.span(low_id), book.span(high_id)))
        what = ("One record at the other extreme, or a change in what he counts part-way "
                "through the series, would move this. Re-run after the next few records "
                "and see whether the sign of S holds.")
    else:
        state = "noise"
        headline = "No direction the test can separate from noise."
        detail = ("Across %s records, Mann-Kendall gives p = %s against alpha %s. The data "
                  "is consistent with no direction at all, whatever the slope looks like." %
                  (book.span(n_id), book.span(p_id),
                   book.span(conventions(book, alpha, power)[0])))
        what = ("That is not the same as flat: it says this many records cannot tell a "
                "direction from the wander. The card below says how many would be needed "
                "for a change of a given size.")
    caveats = [alpha_note(book, alpha, power),
               "The axis is %s, so the slope is %s." % (axis_note, unit)]
    return _state(state, headline, detail, calcs, caveats, what)


# ----------------------------------------------------------------- latest


def latest(store, metric, book, alpha, power, value=None, when=None,
           platform=None):
    view = View(store, metric, platform)
    series = view.series()
    values = [v for _, v, _ in series]
    n = len(values)
    label = label_of(store, metric)
    info = view.info()
    if n < 5:
        n_id = count_calc(book, n, "Records available")
        need_id = book.make(5, "Records this comparison needs",
                            "with fewer than five there is no past that is not itself one "
                            "of the few numbers involved", digits=0)
        return _state("impossible",
                      "Comparing one record with his own past needs %s records, and there "
                      "are %s." % (book.span(need_id), book.span(n_id)),
                      "The comparison needs a past that is not itself one of the few "
                      "numbers in play.", [n_id, need_id],
                      caveats=[alpha_note(book, alpha, power)])
    rest = values[:-1]
    newest = values[-1] if value is None else float(value)
    subject = "the newest record" if value is None else "this value"
    diff = newest - S.mean(rest)
    se = S.sd(rest) / math.sqrt(len(rest))
    t = diff / se if se else None
    p_t = P.t_two_sided_p(t, len(rest) - 1) if t is not None else None
    rank, total = S.rank_of(newest, rest)
    p_rank = min(1.0, 2.0 * min(rank, total - rank + 2) / (total + 1))
    mz = S.modified_z(newest, rest)

    rest_id = count_calc(book, len(rest), "Records in the comparison")
    value_id = book.make(newest, "%s value" % label, "the value being judged",
                         substituted="entered by him" if value is None else "the value he asked about",
                         digits=2, unit=info["unit"])
    diff_id = book.make(
        abs(diff), "Distance from the mean of the rest",
        "d = |x - x̄_rest|, and the direction is read from the sign of x - x̄_rest",
        substituted="|%s - %s|" % (C.fmt(newest, 2), C.fmt(S.mean(rest), 2)),
        digits=2, unit=info["unit"],
        note="Shown as a distance with its direction in words, because a minus sign in a "
             "sentence is easy to misread as a loss.")
    t_id = book.make(
        t, "t for that difference", "t = d / (s_rest / sqrt(n_rest))",
        substituted="%s / (%s / sqrt(%s))" % (C.fmt(diff, 2), C.fmt(S.sd(rest), 2),
                                              book.text(rest_id)),
        digits=3, note="The difference measured in units of the spread of the other records.")
    df_t_id = book.make(len(rest) - 1, "Degrees of freedom", "n_rest - 1", digits=0)
    p_t_id = book.make(
        p_text(p_t), "p for that difference", "p = 2 · (1 - CDF_t(|t|, n_rest - 1))",
        substituted="%s on %s degrees of freedom" % (p_text(p_t), book.text(df_t_id)),
        digits=None,
        note="Assumes the other records are roughly symmetric around their mean. That is an "
             "assumption about his data, and the rank check below does not need it.")
    rank_pos_id = book.make(rank, "Where it ranks", "count of the other records below it, "
                            "plus one", substituted="of %s records in total" % C.fmt(total + 1, 0),
                            digits=0)
    total_id = book.make(total + 1, "Records in the comparison including this one",
                         "n", digits=0)
    rank_id = book.make(
        p_text(p_rank), "p by rank alone", "p = 2 · min(r, n - r + 1) / (n + 1)",
        substituted="it is number %s of %s" % (book.text(rank_pos_id), book.text(total_id)),
        digits=None,
        note="No distribution assumed: it asks how often a fresh value would land this far "
             "out among these values if nothing were different.")
    calcs = [rest_id, df_t_id, value_id, diff_id, t_id, p_t_id, rank_pos_id, total_id,
             rank_id]
    mz_id = None
    if mz is not None:
        mz_id = book.make(
            mz, "Modified z-score", "z_mod = 0.6745 · (x - median) / MAD",
            substituted="0.6745 · (%s - %s) / %s" % (C.fmt(newest, 2),
                                                     C.fmt(S.median(rest), 2),
                                                     C.fmt(S.mad(rest), 3)),
            digits=2,
            note="The 0.6745 is the normal quartile constant. The familiar cut-off of 3.5 is "
                 "a convention from Iglewicz and Hoaglin, not a law, so it is printed here "
                 "and is not what decides the card.")
        calcs.append(mz_id)
    floor_id = book.make(2.0 / (n + 1), "Smallest p the rank check can reach",
                         "p_min = 2 / (n + 1)", substituted="2 / %s" % C.fmt(n + 1, 0),
                         digits=4,
                         note="Rank alone cannot call a single value unusual at his alpha "
                              "until there are enough records for this floor to fall below it.")
    calcs.append(floor_id)
    caveats = [alpha_note(book, alpha, power),
               "The rank check cannot reach his alpha until the floor above is below it; the "
               "t test has no such floor, which is why it is the one deciding."]
    if p_t is not None and p_t < alpha:
        state = "decided"
        headline = "%s is outside his own normal." % subject.capitalize()
        detail = ("It is %s %s the mean of the previous %s, which is %s on %s degrees of "
                  "freedom (p = %s). It ranks %s of %s, so the rank check agrees in direction "
                  "even though it cannot confirm on its own at this count." %
                  (book.span(diff_id), "above" if diff > 0 else "below",
                   book.span(rest_id), book.span(t_id),
                   book.span(df_t_id), book.span(p_t_id),
                   book.span(rank_pos_id), book.span(total_id)))
        what = ("Another record at the same level would make this a new level rather than "
                "a spike.")
    else:
        state = "noise"
        headline = "%s sits inside his own normal." % subject.capitalize()
        detail = ("It is %s %s the mean of the previous %s, with p = %s against alpha %s. "
                  "The spread of the other records is wide enough to produce a value like "
                  "this without anything having changed." %
                  (book.span(diff_id), "above" if diff > 0 else "below", book.span(rest_id),
                   book.span(p_t_id),
                   book.span(conventions(book, alpha, power)[0])))
        what = ("The card below gives the size a difference would need to be for this many "
                "records to catch it.")
    return _state(state, headline, detail, calcs, caveats, what)


# ------------------------------------------------------------------ limit


def limit(store, metric, book, alpha, power, relative=0.10, platform=None):
    view = View(store, metric, platform)
    series = view.series()
    values = [v for _, v, _ in series]
    n = len(values)
    label = label_of(store, metric)
    info = view.info()
    if n < 4:
        n_id = count_calc(book, n, "Records available")
        return _state("impossible",
                      "Too few records to say what this data could detect.",
                      "The spread of %s records is not an estimate of anything yet." %
                      book.span(n_id), [n_id],
                      caveats=[alpha_note(book, alpha, power)])
    sigma = S.sd(values)
    if sigma is None or sigma <= 0:
        n_id = count_calc(book, n, "Records available")
        sigma_id = book.make(0, "%s: standard deviation" % label,
                             "s = sqrt( Σ(x_i - x̄)² / (n-1) )",
                             substituted="every record carries the same value", digits=2,
                             unit=info["unit"])
        return _state("impossible", "Every record carries the same value.",
                      "With no spread at all there is nothing for a test of change to work "
                      "with: every step below divides by that spread. The %s records are "
                      "identical." % book.span(n_id), [n_id, sigma_id],
                      caveats=[alpha_note(book, alpha, power)])
    mde = S.mde_one_sample(sigma, n, alpha, power)
    level_ = S.median(values)
    delta = abs(level_) * relative
    need = S.required_n_one_sample(sigma, delta, alpha, power) if delta else None
    n_id = count_calc(book, n)
    z_sum = P.norm_ppf(1 - alpha / 2) + P.norm_ppf(power)
    z_id = book.make(z_sum, "The two normal quantiles added", "z(1-α/2) + z(power)",
                     substituted="%s + %s" % (C.fmt(P.norm_ppf(1 - alpha / 2), 3),
                                              C.fmt(P.norm_ppf(power), 3)), digits=3,
                     note="Both come from his alpha and power, so a stricter setting makes "
                          "every number on this card bigger.")
    sigma_id = book.make(sigma, "%s: standard deviation" % label,
                         "s = sqrt( Σ(x_i - x̄)² / (n-1) )",
                         substituted="from %s records" % book.text(n_id),
                         digits=2, unit=info["unit"])
    mde_id = book.make(
        mde, "Smallest difference this data can detect",
        "MDE = (z(1-α/2) + z(power)) · s / sqrt(n)",
        substituted="%s · %s / sqrt(%s)" % (book.text(z_id), book.text(sigma_id),
                                            book.text(n_id)),
        digits=2, unit=info["unit"],
        note="A smaller difference than this would be invisible at his alpha and power, "
             "however real it is.")
    level_id = book.make(level_, "%s: median" % label,
                         "median = the middle value of the sorted series", digits=2,
                         unit=info["unit"])
    rel_id = book.make(
        (mde / abs(level_) * 100.0) if level_ else None,
        "That difference as a share of the median", "share = MDE / median · 100",
        substituted="%s / %s · 100" % (book.text(mde_id), book.text(level_id)),
        digits=1, unit="%")
    calcs = [n_id, z_id, sigma_id, mde_id, level_id, rel_id]
    detail = ("With %s records and this spread, a change smaller than %s would not show up "
              "at his alpha and power. That is %s of the median." %
              (book.span(n_id), book.span(mde_id), book.span(rel_id)))
    if need:
        rel_id2 = book.make(relative * 100, "Change asked about",
                            "a share of the median he can change", digits=0, unit="%")
        need_id = book.make(
            need, "Records needed to decide that change",
            "n = ((z(1-α/2) + z(power)) · s / Δ)²",
            substituted="((%s) · %s / %s)²" % (book.text(z_id), book.text(sigma_id),
                                               C.fmt(delta, 2)),
            digits=0,
            note="The count at which a change of that size would be decidable, not a promise "
                 "that it will happen.")
        calcs += [rel_id2, need_id]
        detail += (" For a change of %s he would need %s records; he has %s." %
                   (book.span(rel_id2), book.span(need_id), book.span(n_id)))
    return _state("limit", "What this much data can and cannot see.", detail, calcs,
                  caveats=[alpha_note(book, alpha, power), power_note(book, alpha, power)])


# ------------------------------------------------------------------ ratio


def ratio(store, key, book, alpha, power):
    spec = R.RATIOS[key]
    rows = [r for r in store.rows() if R.value_for(key, r.get("values", {}))]
    if not rows:
        return _state("impossible", "No record carries both parts of %s." % spec["label"],
                      "The ratio needs %s and %s in the same record." %
                      (" + ".join(spec["num"]), spec["den"]), [])
    k_total = 0.0
    n_total = 0.0
    per_record = []
    for row in rows:
        value, k, n = R.value_for(key, row["values"])
        k_total += k
        n_total += n
        per_record.append(value)
    rate = k_total / n_total if n_total else None
    z = P.norm_ppf(1 - alpha / 2)
    proportion = spec["kind"] == "proportion"
    pct = 100.0 if proportion else 1.0
    unit = "%" if proportion else spec["unit"]
    rows_id = count_calc(book, len(rows), "Records carrying both parts")
    k_id = book.make(k_total, "Numerator, summed", "Σ %s" % " + ".join(spec["num"]),
                     substituted="summed over %s records" % book.text(rows_id), digits=1)
    n_id = book.make(n_total, "Denominator, summed", "Σ %s" % spec["den"],
                     substituted="summed over %s records" % book.text(rows_id), digits=1)
    rate_id = book.make(
        rate * pct, "%s, pooled" % spec["label"],
        "rate = Σ numerator / Σ denominator",
        substituted="%s / %s" % (book.text(k_id), book.text(n_id)),
        digits=2, unit=unit,
        note="Pooled, not averaged across records: a record with more reach carries more "
             "weight, because it contains more chances to be counted.")
    calcs = [rows_id, k_id, n_id, rate_id]

    if proportion:
        low, high, _ = P.wilson_interval(k_total, n_total, z)
        cp_low, cp_high = P.clopper_pearson(int(round(k_total)), int(round(n_total)), alpha)
        lo_id = book.make(low * pct, "Lower end of the interval",
                          "Wilson: (p̂ + z²/2n ± z·sqrt(p̂(1-p̂)/n + z²/4n²)) / (1 + z²/n)",
                          substituted="z = %s, n = %s" % (C.fmt(z, 3), book.text(n_id)),
                          digits=2, fixed=True, unit=unit)
        hi_id = book.make(high * pct, "Upper end of the interval", "Wilson score interval",
                          substituted="z = %s, n = %s" % (C.fmt(z, 3), book.text(n_id)),
                          digits=2, fixed=True, unit=unit)
        cp_lo_id = book.make(cp_low * pct, "Lower end, exact",
                             "Clopper-Pearson: the beta quantile at alpha/2",
                             substituted="k = %s, n = %s" % (book.text(k_id),
                                                             book.text(n_id)),
                             digits=2, fixed=True, unit=unit,
                             note="Exact rather than approximate: it can be wider than Wilson "
                                  "when there are few records, and it cannot exclude the truth "
                                  "by construction.")
        cp_hi_id = book.make(cp_high * pct, "Upper end, exact",
                             "Clopper-Pearson: the beta quantile at 1-alpha/2",
                             substituted="k = %s, n = %s" % (book.text(k_id),
                                                             book.text(n_id)),
                             digits=2, fixed=True, unit=unit)
        width_id = book.make((high - low) * pct, "Width of that interval",
                             "width = upper - lower",
                             substituted="%s - %s" % (C.fmt(high * pct, 2),
                                                      C.fmt(low * pct, 2)),
                             digits=2, unit=unit)
        four_id = book.make(4, "The square-root rule",
                            "width shrinks with 1/sqrt(n), so halving it needs four times "
                            "the denominator", digits=0)
        double_id = book.make(n_total * 4, "Denominator needed to halve that width",
                              "4 · n", substituted="%s · %s" % (book.text(four_id),
                                                                book.text(n_id)),
                              digits=0,
                              note="Arithmetic of the square root, not an opinion about how "
                                   "much data he should have.")
        calcs += [lo_id, hi_id, cp_lo_id, cp_hi_id, width_id, four_id, double_id]
        detail = ("Pooled over %s records the rate is %s, and the interval for it runs from "
                  "%s to %s. The exact interval runs from %s to %s. To halve that width the "
                  "denominator would have to reach %s." %
                  (book.span(rows_id), book.span(rate_id), book.span(lo_id),
                   book.span(hi_id), book.span(cp_lo_id), book.span(cp_hi_id),
                   book.span(double_id)))
        caveat = ("The rate is only as good as the two counts behind it: %s is what the "
                  "record says, and nothing here audits it." % (" + ".join(spec["num"])))
    else:
        mean_id = book.make(S.mean(per_record) * pct, "Mean across records",
                            "x̄ = Σr_i / k over the per-record ratios",
                            substituted="over %s records" % book.text(rows_id),
                            digits=2, unit=unit,
                            note="Each record counted once, which is a different question "
                                 "from the pooled figure: this is the typical record, the "
                                 "pooled one is the whole period.")
        median_id = book.make(S.median(per_record) * pct, "Median across records",
                              "median of the per-record ratios", digits=2, unit=unit)
        sd_id = book.make(S.sd(per_record) * pct if len(per_record) > 1 else None,
                          "Standard deviation across records",
                          "s = sqrt( Σ(r_i - r̄)² / (k-1) )", digits=2, unit=unit)
        interval = S.mean_ci(per_record, alpha)
        if interval:
            lo_id = book.make(interval["low"] * pct, "Lower end of the interval",
                              "x̄ ± t(1-α/2, k-1) · s / sqrt(k)",
                              substituted="%s ± %s" % (C.fmt(interval["mean"] * pct, 2),
                                                       C.fmt(interval["half"] * pct, 2)),
                              digits=2, unit=unit,
                              note="An interval for the typical record, from the spread "
                                   "between records rather than from a count.")
            hi_id = book.make(interval["high"] * pct, "Upper end of the interval",
                              "x̄ ± t(1-α/2, k-1) · s / sqrt(k)",
                              substituted="%s ± %s" % (C.fmt(interval["mean"] * pct, 2),
                                                       C.fmt(interval["half"] * pct, 2)),
                              digits=2, unit=unit)
            width_id = book.make((interval["high"] - interval["low"]) * pct,
                                 "Width of that interval", "width = upper - lower",
                                 digits=2, unit=unit)
            four_id = book.make(4, "The square-root rule",
                                "width shrinks with 1/sqrt(n), so halving it needs four "
                                "times the records", digits=0)
            double_id = book.make(len(per_record) * 4, "Records needed to halve that width",
                                  "4 · k", substituted="%s · %s" % (book.text(four_id),
                                                                    book.text(rows_id)),
                                  digits=0)
            calcs += [mean_id, median_id, sd_id, lo_id, hi_id, width_id, four_id,
                      double_id]
            detail = ("This ratio is not a count out of a count, so its interval comes from "
                      "the spread between records rather than from a proportion. Across %s "
                      "records the mean is %s and the median %s; the interval for a typical "
                      "record runs from %s to %s, while the pooled figure is %s. The two "
                      "differ when the records differ in size." %
                      (book.span(rows_id), book.span(mean_id), book.span(median_id),
                       book.span(lo_id), book.span(hi_id), book.span(rate_id)))
        else:
            detail = ("Across %s records the pooled figure is %s and the mean %s." %
                      (book.span(rows_id), book.span(rate_id), book.span(mean_id)))
        caveat = ("A ratio of two of his own numbers is only as good as those two numbers; "
                  "nothing here audits them.")
    return _state("measured", "%s: %s over %s records." % (spec["label"],
                                                           book.span(rate_id),
                                                           book.span(rows_id)),
                  detail, calcs, caveats=[caveat])


# ---------------------------------------------------------------- compare


def compare_values(left, right, view, name_left, name_right, book, alpha, power):
    """Two groups of records compared, with the difference as left minus right.

    Used twice: for a date cut on one platform, and for one platform against
    another. The two are different questions and the card says which one it is.
    """
    info = view.info()
    n1, n2 = len(left), len(right)
    n1_id = count_calc(book, n1, "Records in %s" % name_left)
    n2_id = count_calc(book, n2, "Records in %s" % name_right)
    if n1 < 2 or n2 < 2:
        return _state("impossible",
                      "Two records on each side are the minimum.",
                      "%s has %s and %s has %s." %
                      (name_left, book.span(n1_id), name_right, book.span(n2_id)),
                      [n1_id, n2_id],
                      caveats=[alpha_note(book, alpha, power)])
    mw = P.mann_whitney_exact(right, left)
    mw_exact = mw[1] is not None
    if mw_exact:
        mw_p = mw[1]
    else:
        # repeated values make the exact permutation count undefined; the normal
        # approximation with the tie correction is the honest fallback, and the
        # card says which one it used
        mw_p = P.mann_whitney_z(right, left)[2]
    w = S.welch(left, right, alpha)
    hl = S.hodges_lehmann(left, right)
    d = S.cohen_d(left, right)
    mean_b_id = book.make(S.mean(right), "Mean of %s" % name_right, "x-bar = sum(x)/n",
                          digits=2, unit=info["unit"])
    mean_a_id = book.make(S.mean(left), "Mean of %s" % name_left, "x-bar = sum(x)/n",
                          digits=2, unit=info["unit"])
    diff_id = book.make(
        w["diff"], "Difference of means (%s - %s)" % (name_left, name_right),
        "d = mean(left) - mean(right)",
        substituted="%s - %s" % (book.text(mean_a_id), book.text(mean_b_id)),
        digits=2, fixed=True, unit=info["unit"])
    half_id = book.make(w["half"], "Half-width of the interval",
                        "t(1-alpha/2, df) * sqrt(s1^2/n1 + s2^2/n2)",
                        substituted="df = %s" % C.fmt(w["df"], 2), digits=2, fixed=True,
                        unit=info["unit"])
    low_id = book.make(w["low"], "Lower end of the interval", "d - half-width",
                       substituted="%s - %s" % (book.text(diff_id), book.text(half_id)),
                       digits=2, fixed=True, unit=info["unit"])
    high_id = book.make(w["high"], "Upper end of the interval", "d + half-width",
                        substituted="%s + %s" % (book.text(diff_id), book.text(half_id)),
                        digits=2, fixed=True, unit=info["unit"])
    df_id = book.make(
        w["df"], "Degrees of freedom (Welch)",
        "df = (s1^2/n1 + s2^2/n2)^2 / ((s1^2/n1)^2/(n1-1) + (s2^2/n2)^2/(n2-1))",
        substituted="n1 = %s, n2 = %s" % (book.text(n1_id), book.text(n2_id)), digits=2,
        note="Not n1+n2-2: the two sides are allowed to have different spreads.")
    p_id = book.make(
        p_text(w["p"]), "p (Welch)",
        "t = d / sqrt(s1^2/n1 + s2^2/n2), p = 2 * (1 - CDF_t(|t|, df))",
        substituted="t = %s on %s degrees of freedom" % (C.fmt(w["t"], 3),
                                                         book.text(df_id)),
        digits=None, note="Assumes both sides are roughly symmetric.")
    mw_id = book.make(
        p_text(mw_p),
        "p (Mann-Whitney, exact)" if mw_exact else "p (Mann-Whitney, with ties)",
        "p = twice the smaller tail, counting every arrangement" if mw_exact
        else "p = twice the smaller tail, from the normal approximation with the tie "
             "correction",
        substituted="%s against %s" % (book.text(n1_id), book.text(n2_id)), digits=None,
        note=("No distribution assumed. Two-sided p by doubling the smaller tail, the "
              "convention R's wilcox.test uses.") if mw_exact else
             ("These records repeat values, so the exact count of arrangements is not "
              "defined. The normal approximation with the tie correction is used instead, "
              "which is why this p is approximate and the one beside it is not."))
    hl_id = book.make(hl, "Median pairwise difference",
                      "median over all pairs of (left - right)", digits=2,
                      unit=info["unit"],
                      note="The difference a reader gets from the middle of the data rather "
                           "than from two averages.")
    d_id = book.make(d, "Standardised difference", "d = (mean(left) - mean(right)) / s_pooled",
                     substituted="%s / the pooled spread" % book.text(diff_id), digits=2,
                     note="The gap in units of the spread: under 0.2 small, around 0.5 "
                          "noticeable, above 0.8 large. Those labels are Cohen's convention, "
                          "not arithmetic, and nothing here decides on them.")
    calcs = [n1_id, n2_id, mean_b_id, mean_a_id, diff_id, half_id, low_id, high_id,
             df_id, p_id, mw_id, hl_id, d_id]
    floor = P.mann_whitney_min_p(n1, n2)
    floor_id = book.make(floor, "Smallest p this test can reach",
                         "p_min = 2 / C(n1+n2, n1)",
                         substituted="2 / C(%s, %s)" % (C.fmt(n1 + n2, 0), C.fmt(n1, 0)),
                         digits=4)
    two_id = book.make(P.mann_whitney_min_p(2, 2), "Smallest p at two against two",
                       "p_min = 2 / C(4, 2)", digits=4)
    calcs += [floor_id, two_id]
    caveats = [alpha_note(book, alpha, power),
               "Two records on each side is the floor, and at that size the smallest exact "
               "p is %s." % book.span(two_id)]
    if mw_exact and floor >= alpha:
        return _state("impossible",
                      "%s and %s records cannot decide this." %
                      (book.span(n1_id), book.span(n2_id)),
                      "The smallest two-sided p this test can reach at these counts is %s, "
                      "above his alpha. More records on one side or both is the only thing "
                      "that changes it." % book.span(floor_id), calcs, caveats)
    if w["p"] < alpha or mw_p < alpha:
        state = "decided"
        headline = "The two sides differ by more than their own spread allows."
        detail = ("%s minus %s is %s, and the interval for it runs from %s to %s. Welch "
                  "gives p = %s and the exact rank test gives p = %s." %
                  (name_left, name_right, book.span(diff_id), book.span(low_id),
                   book.span(high_id), book.span(p_id), book.span(mw_id)))
        what = ("A third group, or records from a different period mixed in, would change "
                "what this compares.")
    else:
        state = "noise"
        headline = "The two sides cannot be told apart at this count."
        detail = ("%s minus %s is %s, with an interval from %s to %s that contains zero. "
                  "Welch gives p = %s and the exact rank test p = %s." %
                  (name_left, name_right, book.span(diff_id), book.span(low_id),
                   book.span(high_id), book.span(p_id), book.span(mw_id)))
        what = ("The interval says how big a real difference could still be hiding inside "
                "this one.")
    return _state(state, headline, detail, calcs, caveats, what)


def compare(store, metric, cut, book, alpha, power, platform=None):
    """One platform's records before a date against its records from that date."""
    view = View(store, metric, platform)
    series = view.series()
    left = [v for d, v, _ in series if d >= cut]
    right = [v for d, v, _ in series if d < cut]
    judgment = compare_values(left, right, view, "from %s" % cut, "before %s" % cut,
                              book, alpha, power)
    judgment["caveats"] = judgment["caveats"] + [
        "This compares two periods of one platform's records; it is not a trend."]
    return judgment


# --------------------------------------------------------------- forecast


def forecast(store, metric, book, alpha, power, platform=None):
    view = View(store, metric, platform)
    series = view.series()
    values = [v for _, v, _ in series]
    n = len(values)
    label = label_of(store, metric)
    info = view.info()
    if n < 5:
        n_id = count_calc(book, n, "Records available")
        need_id = book.make(5, "Records a forecast needs", "a shape cannot be read from "
                            "fewer", digits=0)
        return _state("impossible", "A forecast needs more than %s records." %
                      book.span(n_id), "%s records cannot show a shape." % book.span(n_id),
                      [n_id, need_id])
    xs, unit, axis_note = x_axis(view.rows())
    fit = T.ols(xs, values)
    pi = T.prediction_interval(fit, xs[-1] + 1, alpha)
    yhat_id = book.make(pi["yhat"], "Next record, best line", "ŷ = a + b·t",
                        substituted="a = %s, b = %s, at the next step" % (
                            C.fmt(fit["intercept"], 2),
                            C.fmt(fit["slope"], slope_digits(fit["slope"]))),
                        digits=2, unit=info["unit"])
    half_id = book.make(pi["half"], "Half-width of the interval",
                        "t(1-α/2, n-2) · s · sqrt(1 + 1/n + (t0 - t̄)²/Σ(t-t̄)²)",
                        substituted="s = %s, n = %s" % (C.fmt(fit["se_resid"], 2),
                                                        C.fmt(n, 0)),
                        digits=2, fixed=True, unit=info["unit"],
                        note="The three terms are the spread of the data, the uncertainty of "
                             "where the line sits, and how far ahead the step is.")
    low_id = book.make(pi["low"], "Lower end of the interval", "ŷ - half-width",
                       substituted="%s - %s" % (book.text(yhat_id), book.text(half_id)),
                       digits=2, fixed=True, unit=info["unit"])
    high_id = book.make(pi["high"], "Upper end of the interval", "ŷ + half-width",
                        substituted="%s + %s" % (book.text(yhat_id), book.text(half_id)),
                        digits=2, fixed=True, unit=info["unit"],
                        note="An interval for one future record, not for the line's average: "
                             "it is wide because a single record can land anywhere the spread "
                             "allows.")
    calcs = [yhat_id, half_id, low_id, high_id]
    if book.value(low_id) == book.value(high_id):
        # A perfect line has no residual spread, so the interval has no width. Printing
        # "from X to X" would look like an interval and read as certainty.
        detail = ("One step ahead the line puts it at %s, and the interval for a single "
                  "future record collapses to %s: his records fall on one line exactly, so "
                  "the spread the interval is built from is zero. A zero-width interval is "
                  "a property of these numbers, not a promise that the next record lands on "
                  "the line." % (book.span(yhat_id), book.span(low_id)))
    else:
        detail = ("One step ahead the line puts it at %s, and the interval for a single "
                  "future record runs from %s to %s. The interval is the answer; the middle "
                  "number is not a prediction he should plan on." %
                  (book.span(yhat_id), book.span(low_id), book.span(high_id)))
    return _state("forecast", "One step ahead, as an interval.", detail, calcs,
                  [alpha_note(book, alpha, power),
                   "The axis is %s, so one step is one %s." % (axis_note,
                                                               unit.replace("per ", ""))],
                  "Two more records would narrow this; nothing else will.")


# ------------------------------------------------------------------- all


def judge_metric(store, metric, book, alpha, power, platform=None):
    """Every judgment for one metric on one platform.

    platform=None means "his records for this metric", which is only safe when
    they all come from the same platform; the caller decides, and the report
    loops the platforms so a trend is never fitted across two populations.
    """
    view = View(store, metric, platform)
    out = {"metric": metric, "platform": platform, "label": view.label(),
           "n": len(view.series()), "judgments": []}
    out["judgments"].append(("Level", level(store, metric, book, alpha, power, platform)))
    out["judgments"].append(("Trend", trend(store, metric, book, alpha, power, platform)))
    out["judgments"].append(("Newest record",
                             latest(store, metric, book, alpha, power, platform=platform)))
    out["judgments"].append(("What this data can see",
                             limit(store, metric, book, alpha, power, platform=platform)))
    out["judgments"].append(("One step ahead",
                             forecast(store, metric, book, alpha, power, platform)))
    return out


def compare_platforms(store, metric, a, b, book, alpha, power):
    """Two platforms against each other, rather than a trend through both.

    This is the honest single view across platforms: a comparison of one
    platform's records with another's, which says on the card that the two are
    different populations being compared, not one series.
    """
    view_a = View(store, metric, a)
    view_b = View(store, metric, b)
    left = [v for _, v, _ in view_a.series()]
    right = [v for _, v, _ in view_b.series()]
    name_a = a or "no platform"
    name_b = b or "no platform"
    judgment = compare_values(left, right, view_a, name_a, name_b, book, alpha, power)
    return judgment


def judge_ratio(store, key, book, alpha, power):
    out = {"metric": key, "label": R.RATIOS[key]["label"], "n": len(store.rows()),
           "judgments": [("Ratio", ratio(store, key, book, alpha, power))]}
    return out
