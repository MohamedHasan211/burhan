"""burhan_selftest -- the tool checking itself, with values known outside this code.

Every check below is either a published table value, an exact combinatoric
count, or an identity that must hold whatever the implementation does. The count
printed at the end is the honest measure of how much of the tool has been
exercised on this machine, right now, in this install.
"""
import io
import json
import math
import os
import re
import shutil
import tempfile
import urllib.error

import burhan_calc as C
import burhan_judge as J
import burhan_prob as P
import burhan_ratio as R
import burhan_report as Rep
import burhan_stats as S
import burhan_store as ST
import burhan_trend as T
import burhan_update as U

CHECKS = []


def check(name):
    def register(fn):
        CHECKS.append((name, fn))
        return fn
    return register


def near(a, b, tol=1e-6):
    assert a is not None, "got None, expected %r" % (b,)
    assert abs(a - b) <= tol, "got %.12g, expected %.12g (tolerance %g)" % (a, b, tol)


def sample_store(path=None):
    store = ST.Store(path or os.path.join(tempfile.mkdtemp(), "burhan.json")).load()
    for i in range(12):
        base = 1800 + i * 90
        store.add_row("2026-12-%02d" % (i + 1), "tiktok",
                      {"reach": base, "likes": int(base * 0.02), "comments": 5,
                       "shares": 3, "saves": 8, "followers": 1800 + i * 20},
                      source="selftest sample")
    return store


# ------------------------------------------------------------------- normal


@check("normal CDF at zero is one half")
def _():
    near(P.norm_cdf(0.0), 0.5)


@check("normal inverse at 0.975 is 1.959964 (every table)")
def _():
    near(P.norm_ppf(0.975), 1.959963984540054, 1e-9)


@check("normal inverse round-trips through the CDF")
def _():
    for p in (0.001, 0.01, 0.3, 0.5, 0.84, 0.99, 0.999):
        near(P.norm_cdf(P.norm_ppf(p)), p, 1e-10)


@check("two-sided z of 1.96 is about 0.05")
def _():
    near(P.norm_two_sided_p(1.959964), 0.05, 1e-5)


# --------------------------------------------------------------- student t


@check("t at 0.975 with 20 df is 2.085963 (table value)")
def _():
    near(P.t_ppf(0.975, 20), 2.085963447265837, 1e-6)


@check("t at 0.975 with 1 df is 12.706 (table value)")
def _():
    near(P.t_ppf(0.975, 1), 12.706204736174699, 1e-6)


@check("t CDF is symmetric about zero")
def _():
    for df in (1, 3, 10, 47):
        near(P.t_cdf(-1.3, df), 1.0 - P.t_cdf(1.3, df), 1e-10)


@check("t with 2 df at 4.302653 leaves 0.025 above (table value)")
def _():
    near(1.0 - P.t_cdf(4.302653, 2), 0.025, 1e-6)


# ------------------------------------------------------------- incomplete beta


@check("incomplete beta with a=b=1 is x itself")
def _():
    for x in (0.05, 0.3, 0.9):
        near(P.betai(1.0, 1.0, x), x, 1e-10)


@check("beta quantile inverts the incomplete beta")
def _():
    near(P.betai(2.0, 3.0, P.beta_ppf(0.4, 2.0, 3.0)), 0.4, 1e-8)


# ------------------------------------------------------------------ binomial


@check("binomial two-sided p of 8 out of 10 against a half is 0.109375")
def _():
    near(P.binom_test_two_sided(8, 10, 0.5), 0.109375, 1e-9)


@check("binomial CDF at n is one")
def _():
    near(P.binom_cdf(10, 10, 0.37), 1.0, 1e-12)


@check("binomial tail at the mean is above a half")
def _():
    assert P.binom_test_greater(5, 10, 0.5) > 0.5


@check("the smallest two-sided p at 10 trials against a half is 2/1024")
def _():
    near(P.binom_sf_floor(10, 0.5), 2.0 / 1024.0, 1e-12)


# ------------------------------------------------------------------- poisson


@check("poisson tail with k=0 is one")
def _():
    near(P.poisson_test_greater(0, 3.0), 1.0, 1e-12)


@check("poisson pmf sums to one")
def _():
    near(sum(P.poisson_pmf(k, 4.2) for k in range(0, 60)), 1.0, 1e-9)


# ---------------------------------------------------------------- proportion


@check("Wilson interval of 8 out of 10 runs 0.4902 to 0.9433")
def _():
    low, high, _ = P.wilson_interval(8, 10, 1.959963984540054)
    near(low, 0.4901624714648082, 1e-9)
    near(high, 0.9433178485609942, 1e-9)


@check("exact interval with no successes has upper end 1-0.025^(1/10)")
def _():
    low, high = P.clopper_pearson(0, 10, 0.05)
    near(low, 0.0)
    near(high, 1.0 - 0.025 ** 0.1, 1e-9)


@check("the exact interval always contains the estimate")
def _():
    for k, n in ((0, 5), (3, 9), (9, 9), (50, 100)):
        low, high = P.clopper_pearson(k, n, 0.05)
        assert low <= float(k) / n <= high, "k=%d n=%d gave [%s, %s]" % (k, n, low, high)


@check("trials needed to estimate a half to two points at 95% is 2401")
def _():
    near(P.required_n_precision(1.959963984540054, 0.5, 0.02), 2401, 1)


# ----------------------------------------------------------------------- 2x2


@check("Fisher on a perfect four-against-four table is 2/70")
def _():
    near(P.fisher_exact(4, 0, 0, 4), 2.0 / 70.0, 1e-12)


@check("Fisher on an all-empty column is one")
def _():
    near(P.fisher_exact(0, 5, 0, 5), 1.0)


# ------------------------------------------------------------------ rank tests


@check("exact Mann-Whitney on three against three fully separated is 0.1")
def _():
    u, p, ok = P.mann_whitney_exact([1, 2, 3], [4, 5, 6])
    assert ok
    near(u, 0.0)
    near(p, 0.1, 1e-12)


@check("the exact rank test refuses to answer with ties, and says so")
def _():
    u, p, ok = P.mann_whitney_exact([1, 2, 2], [2, 3, 4])
    assert not ok and u is None and p is None


@check("the smallest exact p at three against three is 2/20")
def _():
    near(P.mann_whitney_min_p(3, 3), 0.1, 1e-12)


@check("rank sums are counted correctly (3 of 6 gives 20 arrangements)")
def _():
    assert sum(P._rank_sum_counts(3, 3)) == math.comb(6, 3)


# ------------------------------------------------------------------ statistics


@check("mean, median and sample SD of 1..10")
def _():
    data = list(range(1, 11))
    near(S.mean(data), 5.5)
    near(S.median(data), 5.5)
    near(S.sd(data), 3.0276503540974917, 1e-12)


@check("quantile type 7 at a quarter of 1..10 is 3.25")
def _():
    near(S.quantile(list(range(1, 11)), 0.25), 3.25)


@check("median absolute deviation of 1..9 is 2")
def _():
    near(S.mad(list(range(1, 10))), 2.0)


@check("coefficient of variation of a constant series is zero")
def _():
    near(S.cv([7, 7, 7, 7]), 0.0)


@check("Welch on two clearly separated groups finds the difference")
def _():
    result = S.welch([10, 12, 11, 13, 12], [20, 22, 19, 21, 23])
    near(result["diff"], -9.4, 1e-9)
    assert result["p"] < 0.001


@check("Welch's interval contains the difference it is built on")
def _():
    result = S.welch([10, 12, 11, 13, 12], [20, 22, 19, 21, 23])
    assert result["low"] <= result["diff"] <= result["high"]


@check("standardised difference of identical groups is zero")
def _():
    near(S.cohen_d([1, 2, 3], [1, 2, 3]), 0.0)


@check("Hodges-Lehmann of a constant shift is that shift")
def _():
    near(S.hodges_lehmann([5, 6, 7], [1, 2, 3]), 4.0)


@check("the smallest detectable difference shrinks with the square root of n")
def _():
    a = S.mde_one_sample(10.0, 4)
    b = S.mde_one_sample(10.0, 16)
    near(a / b, 2.0, 1e-9)


@check("records needed for a 10% change is the inverse of the MDE formula")
def _():
    n = S.required_n_one_sample(10.0, 2.0)
    mde = S.mde_one_sample(10.0, n)
    assert mde <= 2.0 * 1.0001, "n=%s gives MDE %s" % (n, mde)


@check("modified z-score of the median is zero")
def _():
    near(S.modified_z(5, [1, 2, 5, 8, 9]), 0.0)


@check("modified z-score of a value one MAD out is 0.6745")
def _():
    near(S.modified_z(8, [1, 2, 5, 8, 9]), 0.6745, 1e-9)


@check("modified z-score is undefined when half the records are identical")
def _():
    assert S.modified_z(5, [1, 5, 9, 5, 5]) is None


@check("a fresh value at either end of n+1 has probability 2/(n+1)")
def _():
    near(S.largest_is_unusual_p(9), 0.2)


# --------------------------------------------------------------------- trend


@check("least squares on the textbook series gives slope 0.6, intercept 2.2, R2 0.6")
def _():
    fit = T.ols([1, 2, 3, 4, 5], [2, 4, 5, 4, 5])
    near(fit["slope"], 0.6, 1e-12)
    near(fit["intercept"], 2.2, 1e-12)
    near(fit["r2"], 0.6, 1e-12)


@check("Mann-Kendall S on a strictly rising series of five is 10")
def _():
    near(T.mann_kendall([1, 2, 3, 4, 5])["s"], 10)


@check("the exact Mann-Kendall p on five rising points is 2/120")
def _():
    near(T.mann_kendall([1, 2, 3, 4, 5])["exact_p"], 2.0 / 120.0, 1e-12)


@check("Mann-Kendall on a shuffled series gives S near zero")
def _():
    assert abs(T.mann_kendall([5, 1, 3, 2, 4])["s"]) < 3


@check("Theil-Sen slope of a perfect line is that slope")
def _():
    near(T.theil_sen([0, 1, 2, 3, 4], [1, 3, 5, 7, 9])["slope"], 2.0, 1e-12)


@check("Theil-Sen survives one wild point that least squares does not")
def _():
    x = [0, 1, 2, 3, 4, 5, 6]
    y = [10, 11, 12, 13, 14, 15, 400]
    assert abs(T.theil_sen(x, y)["slope"] - 1.0) < 0.5
    assert T.ols(x, y)["slope"] > 20


@check("compound growth of doubling over ten periods is 7.177%")
def _():
    near(T.cagr(100, 200, 10), 0.07177346253629313, 1e-12)


@check("doubling time at 7.177% a period is ten periods")
def _():
    near(T.doubling_periods(T.cagr(100, 200, 10)), 10.0, 1e-9)


@check("a series that falls on one line exactly says its interval has no width")
def _():
    """reach in the sample store is exactly 1800 + 90 a day, so its spread is zero.

    A zero-width interval printed as "from X to X" would look like an interval and read
    as certainty. The card has to say why it has no width.
    """
    store = sample_store()
    book = C.Book(mode="html")
    forecast_card = J.forecast(store, "reach", book, 0.05, 0.8)
    assert "collapses" in forecast_card["detail"], forecast_card["detail"]
    assert "not a promise" in forecast_card["detail"], forecast_card["detail"]
    trend_card = J.trend(store, "reach", book, 0.05, 0.8)
    assert "fall on one line exactly" in trend_card["detail"], trend_card["detail"]


@check("the forecast interval contains its own centre")
def _():
    fit = T.ols(list(range(10)), [5, 7, 6, 8, 9, 11, 10, 12, 13, 15])
    pi = T.prediction_interval(fit, 10)
    assert pi["low"] < pi["yhat"] < pi["high"]


# --------------------------------------------------------------------- ratios


@check("engagement rate is the four counts over reach")
def _():
    value, k, n = R.value_for("engagement_rate",
                              {"reach": 2200, "likes": 40, "comments": 6, "shares": 3,
                               "saves": 9})
    near(value, 58.0 / 2200.0)
    near(k, 58.0)
    near(n, 2200.0)


@check("a ratio with a missing part is not computed at all")
def _():
    assert R.value_for("engagement_rate", {"reach": 2200, "likes": 40}) is None


@check("a ratio with a zero denominator is not computed at all")
def _():
    assert R.value_for("save_rate", {"reach": 0, "saves": 3}) is None


# ---------------------------------------------------------------------- store


@check("a record survives a save and a load")
def _():
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "burhan.json")
    store = ST.Store(path).load()
    store.add_row("2026-12-01", "tiktok", {"reach": 2200}, source="typed in the self-test")
    store.save()
    again = ST.Store(path).load()
    series = again.series("reach")
    assert len(series) == 1 and series[0][1] == 2200
    assert again.rows()[0]["source"] == "typed in the self-test"
    shutil.rmtree(folder, ignore_errors=True)


@check("a CSV is read once and refused the second time")
def _():
    folder = tempfile.mkdtemp()
    csv_path = os.path.join(folder, "export.csv")
    with open(csv_path, "w", encoding="utf-8") as fh:
        fh.write("date,platform,reach\n2026-12-01,tiktok,2200\n2026-12-02,tiktok,2300\n")
    store = ST.Store(os.path.join(folder, "b.json")).load()
    first = store.import_csv(csv_path)
    second = store.import_csv(csv_path)
    assert first["added"] == 2, first
    assert second.get("skipped"), second
    assert "sha256" in store.rows()[0]["source"]
    shutil.rmtree(folder, ignore_errors=True)


@check("an unknown column becomes a metric with the name he typed")
def _():
    folder = tempfile.mkdtemp()
    csv_path = os.path.join(folder, "export.csv")
    with open(csv_path, "w", encoding="utf-8") as fh:
        fh.write("date,platform,وصول\n2026-12-01,tiktok,900\n")
    store = ST.Store(os.path.join(folder, "b.json")).load()
    store.import_csv(csv_path)
    assert "وصول" in store.metrics_used()
    assert store.label("وصول") == "وصول"
    shutil.rmtree(folder, ignore_errors=True)


# ------------------------------------------------------------------- judgment


@check("a clean rising series is decided as a trend")
def _():
    store = sample_store()
    book = C.Book(mode="text")
    judgment = J.trend(store, "reach", book, 0.05, 0.8)
    assert judgment["state"] == "decided", judgment["state"]


@check("three records cannot decide a trend, and the card says why")
def _():
    folder = tempfile.mkdtemp()
    store = ST.Store(os.path.join(folder, "b.json")).load()
    for i, value in enumerate([100, 300, 200]):
        store.add_row("2026-12-0%d" % (i + 1), "x", {"reach": value})
    book = C.Book(mode="text")
    judgment = J.trend(store, "reach", book, 0.05, 0.8)
    assert judgment["state"] == "impossible", judgment["state"]
    shutil.rmtree(folder, ignore_errors=True)


@check("a series too short to decide is never called inside the noise")
def _():
    folder = tempfile.mkdtemp()
    for n in (3, 4):
        store = ST.Store(os.path.join(folder, "n%d.json" % n)).load()
        for i, value in enumerate([100, 260, 190, 300][:n]):
            store.add_row("2026-12-0%d" % (i + 1), "x", {"reach": value})
        floor = 2.0 / float(math.factorial(n))
        for alpha in (0.05, 0.01, 0.20):
            book = C.Book(mode="text")
            judgment = J.trend(store, "reach", book, alpha, 0.8)
            if floor >= alpha:
                assert judgment["state"] == "impossible", (n, alpha, judgment["state"])
            else:
                assert judgment["state"] in ("decided", "noise"), (n, alpha,
                                                                  judgment["state"])
    shutil.rmtree(folder, ignore_errors=True)


def scattered_store(path=None):
    """sample_store's shape, with the record-to-record scatter real numbers have.

    sample_store's reach is exactly 1800 + 90 a day: its spread is zero, which is what
    the zero-width check needs and what a check on how an interval's two ends are
    printed cannot use, because that interval has no two ends.
    """
    store = ST.Store(path or os.path.join(tempfile.mkdtemp(), "burhan.json")).load()
    wobble = [0, 140, -90, 210, 60, -150, 120, 30, 180, -60, 90, 250]
    for i in range(12):
        base = 1800 + i * 90 + wobble[i]
        store.add_row("2026-12-%02d" % (i + 1), "tiktok",
                      {"reach": base, "likes": int(base * 0.02), "comments": 5,
                       "shares": 3, "saves": 8, "followers": 1800 + i * 20},
                      source="selftest sample with scatter")
    return store


def _decimals(text):
    """How many digits after the decimal point a rendered number carries."""
    clean = text.replace(",", "").strip()
    return len(clean.split(".")[1]) if "." in clean else 0


def _rendered_report():
    store = scattered_store()
    book = C.Book(mode="html")
    ids = Rep.record_calcs(store, book, store.rows("reach"), ["reach", "likes"])
    judged = J.judge_metric(store, "reach", book, 0.05, 0.8)
    compared = J.compare(store, "reach", "2026-12-07", book, 0.05, 0.8)
    forecasted = J.forecast(store, "reach", book, 0.05, 0.8)
    return Rep.build(store, book, [
        {"title": "Reach", "metric": "reach", "row_ids": ids,
         "table": Rep.table_for(store, book, "reach", ids),
         "judgments": judged["judgments"] + [("Before and after", compared),
                                             ("One step ahead", forecasted)]}],
        {"version": "x", "generated": "now", "data_path": "x"})


def _visible_sentences(html_text):
    """The page's own sentences with the tags taken out, which is what he reads."""
    body = re.sub(r"<details class=\"calc\".*?</details>", " ", html_text, flags=re.S)
    body = re.sub(r"<[^>]+>", "", body)
    return re.sub(r"[ \t]+", " ", body)


@check("a slope and both ends of its interval carry the same precision on the page")
def _():
    """This check reads the rendered sentence, not the Calc objects.

    The digits attribute can be right while the formatter trims the zeros away, and
    then the page disagrees with the object that was checked. So the assertion is on
    the text he would read.
    """
    text = _visible_sentences(_rendered_report())
    pattern = re.compile(r"Theil-Sen slope is ([\-\d,]+(?:\.\d+)?).*?"
                         r"from ([\-\d,]+(?:\.\d+)?).*?"
                         r"to ([\-\d,]+(?:\.\d+)?)", re.S)
    found = pattern.findall(text)
    assert found, "no slope sentence on the page at all"
    for estimate, low, high in found:
        counts = {_decimals(estimate), _decimals(low), _decimals(high)}
        assert len(counts) == 1, ("slope %s, interval %s to %s carries %s decimals"
                                  % (estimate, low, high, sorted(counts)))
        # a slope is chosen to carry two, four or five decimals; a rendered slope with
        # fewer than two means the formatter trimmed a zero that was chosen
        assert min(counts) >= 2, ("slope %s, interval %s to %s renders with %s decimals"
                                  % (estimate, low, high, sorted(counts)))


@check("a comparison card's difference and its interval ends carry one precision")
def _():
    text = _visible_sentences(_rendered_report())
    pattern = re.compile(r"is ([\-\d,]+(?:\.\d+)?), and the interval for it runs from "
                         r"([\-\d,]+(?:\.\d+)?) to ([\-\d,]+(?:\.\d+)?)")
    found = pattern.findall(text)
    assert found, "no comparison sentence on the page at all"
    for diff, low, high in found:
        counts = {_decimals(diff), _decimals(low), _decimals(high)}
        assert len(counts) == 1, ("difference %s, interval %s to %s carries %s decimals"
                                  % (diff, low, high, sorted(counts)))


@check("a forecast's interval ends carry one precision")
def _():
    text = _visible_sentences(_rendered_report())
    pattern = re.compile(r"interval for a single future record runs from "
                         r"([\-\d,]+(?:\.\d+)?)[^.]*?to ([\-\d,]+(?:\.\d+)?)")
    found = pattern.findall(text)
    assert found, "no forecast sentence on the page at all"
    for low, high in found:
        counts = {_decimals(low), _decimals(high)}
        assert len(counts) == 1, "interval %s to %s carries %s decimals" % (
            low, high, sorted(counts))


@check("a stricter alpha can turn a decided trend into noise")
def _():
    store = sample_store()
    book = C.Book(mode="text")
    assert J.trend(store, "reach", book, 0.05, 0.8)["state"] == "decided"
    book2 = C.Book(mode="text")
    loose = ST.Store(store.path)
    loose.doc = store.doc
    loose.set_setting("alpha", 1e-9)
    assert J.trend(loose, "reach", book2, 1e-9, 0.8)["state"] == "noise"


@check("a value he asks about is judged against his own record")
def _():
    store = sample_store()
    book = C.Book(mode="text")
    high = J.latest(store, "reach", book, 0.05, 0.8, value=999999)
    assert high["state"] == "decided", high["state"]


@check("a value inside his own spread is called inside the noise")
def _():
    store = sample_store()
    book = C.Book(mode="text")
    middle = S.median([v for _, v, _ in store.series("reach")][:-1])
    judgment = J.latest(store, "reach", book, 0.05, 0.8, value=middle)
    assert judgment["state"] == "noise", judgment["state"]


@check("every judgment carries at least one calculation")
def _():
    store = sample_store()
    book = C.Book(mode="text")
    judged = J.judge_metric(store, "reach", book, 0.05, 0.8)
    for name, judgment in judged["judgments"]:
        assert judgment["calcs"], "%s has no calculation" % name
        for calc_id in judgment["calcs"]:
            assert book.get(calc_id) is not None


@check("the difference on a comparison card carries the sign of its label")
def _():
    store = sample_store()
    book = C.Book(mode="text")
    judgment = J.compare(store, "reach", "2026-12-07", book, 0.05, 0.8)
    detail = judgment["detail"]
    tail = detail.split(" is ", 1)[1][:30]
    assert "-" not in tail, detail


# --------------------------------------------------------------------- report


@check("the report is one file with no scripts and no outside links")
def _():
    store = sample_store()
    book = C.Book(mode="html")
    ids = Rep.record_calcs(store, book, store.rows("reach"), ["reach", "likes"])
    judged = J.judge_metric(store, "reach", book, 0.05, 0.8)
    html_text = Rep.build(store, book, [{"title": "Reach", "metric": "reach",
                                         "row_ids": ids,
                                         "table": Rep.table_for(store, book, "reach", ids),
                                         "judgments": judged["judgments"]}],
                          {"version": "x", "generated": "now", "data_path": "x"})
    assert "<script" not in html_text.lower()
    assert "http://" not in html_text and "https://" not in html_text


@check("every number in the report carries its calculation")
def _():
    store = sample_store()
    book = C.Book(mode="html")
    ids = Rep.record_calcs(store, book, store.rows("reach"), ["reach", "likes"])
    judged = J.judge_metric(store, "reach", book, 0.05, 0.8)
    judged_ratio = J.judge_ratio(store, "engagement_rate", book, 0.05, 0.8)
    html_text = Rep.build(store, book, [
        {"title": "Reach", "metric": "reach", "row_ids": ids,
         "table": Rep.table_for(store, book, "reach", ids),
         "judgments": judged["judgments"]},
        {"title": "Engagement", "metric": "engagement_rate", "row_ids": {},
         "table": "", "judgments": judged_ratio["judgments"]}],
        {"version": "x", "generated": "now", "data_path": "x"})
    ok, offenders = Rep.check_numbers(html_text)
    assert ok, "numbers without a calculation: %s" % offenders


@check("the demo report carries the demo banner")
def _():
    store = sample_store()
    book = C.Book(mode="html")
    html_text = Rep.build(store, book, [], {"version": "x", "generated": "now",
                                            "data_path": "x", "demo": True})
    assert "Demo data" in html_text


# --------------------------------------------------------------------- update


@check("version numbers compare as versions, not as text")
def _():
    assert U.version_tuple("1.10.0") > U.version_tuple("1.9.9")
    assert U.version_tuple("1.0") == U.version_tuple("1.0.0")
    assert U.version_tuple("2.0.0") > U.version_tuple("1.99.99")


@check("a manifest lists a hash for every file it names")
def _():
    # Bytes, not text: a text-mode write turns \n into \r\n on Windows, and then the
    # hash of what is on disk is not the hash of what was written. The tool is built
    # for Windows, so this check has to hold there.
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "burhan.py")
    with open(path, "wb") as fh:
        fh.write(b"x = 1\n")
    doc = U.make_manifest(folder, "9.9.9", "self-test")
    assert doc["version"] == "9.9.9"
    assert doc["files"]["burhan.py"] == U._sha256(b"x = 1\n")
    assert U._sha256(open(path, "rb").read()) == U._sha256(b"x = 1\n")
    shutil.rmtree(folder, ignore_errors=True)


@check("the updater refuses a file that does not match its hash")
def _():
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "burhan.py")
    with open(path, "wb") as fh:
        fh.write(b"x = 1\n")
    U.make_manifest(folder, "9.9.9")
    with open(path, "wb") as fh:
        fh.write(b"x = 2\n")
    result = U.apply("1.0.0", folder)
    assert not result["ok"] and "hash" in result["error"], result
    shutil.rmtree(folder, ignore_errors=True)


# --------------------------------------------------------------------- window


@check("the window's page sits next to the code and needs nothing from outside")
def _():
    page = os.path.join(os.path.dirname(os.path.abspath(__file__)), "burhan_ui.html")
    assert os.path.isfile(page), "burhan_ui.html is missing"
    text = io.open(page, encoding="utf-8").read()
    assert "http://" not in text.replace("http://127.0.0.1", "")
    assert "https://" not in text
    assert "<script" in text


@check("the window's server answers with the records it was given")
def _():
    import threading
    import urllib.request
    import burhan_ui
    folder = tempfile.mkdtemp()
    # This check also runs inside the staging folder of an update, while the window
    # that started the update is still listening on BURHAN_UI_PORT. A self-test that
    # took that port would fail for a reason that has nothing to do with the code.
    held_port = os.environ.pop("BURHAN_UI_PORT", None)
    try:
        httpd, url = burhan_ui.make_server(0, os.path.join(folder, "burhan.json"))
    finally:
        if held_port is not None:
            os.environ["BURHAN_UI_PORT"] = held_port
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        base = "http://127.0.0.1:%d" % httpd.server_address[1]
        token = url.split("k=")[1]
        with urllib.request.urlopen(base + "/api/state?k=" + token, timeout=10) as response:
            state = json.loads(response.read().decode("utf-8"))
        assert state["version"], state
        assert "metrics" in state and "records" in state
        try:
            urllib.request.urlopen(base + "/api/state", timeout=10)
            raise AssertionError("the server answered without the token")
        except urllib.error.HTTPError as exc:
            assert exc.code == 403, exc.code
    finally:
        httpd.shutdown()
        httpd.server_close()
        shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------------- shape


@check("run.bat only calls commands that exist")
def _():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run.bat")
    if not os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    known = set()
    import burhan
    parser = burhan.build_parser()
    for action in parser._actions:
        if hasattr(action, "choices") and action.choices:
            known = set(action.choices)
    for match in re.finditer(r"burhan\.py\s+([a-z]+)", text):
        assert match.group(1) in known, "run.bat calls an unknown command: %s" % match.group(1)


@check("the module set is complete: every file the updater ships exists")
def _():
    here = os.path.dirname(os.path.abspath(__file__))
    for name in U.SHIP:
        if name in ("install.ps1", "install.py", "README.md", "run.bat"):
            continue
        assert os.path.isfile(os.path.join(here, name)), "missing %s" % name


# ----------------------------------------------------------------------- run


def run(verbose=True):
    passed = 0
    failures = []
    for name, fn in CHECKS:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - a failed check is a result, not a crash
            failures.append((name, "%s: %s" % (type(exc).__name__, exc)))
            if verbose:
                print("  [fail] %s -- %s: %s" % (name, type(exc).__name__, exc))
        else:
            passed += 1
            if verbose:
                print("  [ ok ] %s" % name)
    return (not failures), passed, len(CHECKS), failures
