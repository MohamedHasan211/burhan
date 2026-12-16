"""burhan_stats -- descriptive statistics and the two-sample comparisons.

Each function returns plain numbers; the module that builds a judgment is the
one that turns them into a Calc with a formula a reader can follow. Tests live
in tests/test_stats.py and use textbook values, not values from this code.
"""
import math

import burhan_prob as P


def mean(x):
    return sum(x) / float(len(x)) if x else None


def median(x):
    return quantile(x, 0.5)


def quantile(x, p):
    """Quantile, type 7: the definition R and numpy use by default."""
    if not x:
        return None
    s = sorted(x)
    if len(s) == 1:
        return float(s[0])
    h = (len(s) - 1) * p
    lo = int(math.floor(h))
    hi = min(lo + 1, len(s) - 1)
    return float(s[lo]) + (h - lo) * (float(s[hi]) - float(s[lo]))


def variance(x):
    """Sample variance, denominator n-1."""
    if len(x) < 2:
        return None
    m = mean(x)
    return sum((v - m) ** 2 for v in x) / float(len(x) - 1)


def sd(x):
    v = variance(x)
    return None if v is None else math.sqrt(v)


def mad(x, scaled=False):
    """Median absolute deviation. Scaled by 1.4826 to be comparable with an SD."""
    if not x:
        return None
    m = median(x)
    raw = median([abs(v - m) for v in x])
    return 1.4826 * raw if scaled else raw


def iqr(x):
    return quantile(x, 0.75) - quantile(x, 0.25)


def cv(x):
    """Coefficient of variation: the spread as a fraction of the level."""
    m = mean(x)
    s = sd(x)
    if not m or s is None:
        return None
    return s / abs(m)


def standard_error(x):
    s = sd(x)
    if s is None:
        return None
    return s / math.sqrt(len(x))


def mean_ci(x, alpha=0.05):
    """Confidence interval for the mean using Student's t."""
    n = len(x)
    if n < 2:
        return None
    m = mean(x)
    se = standard_error(x)
    df = n - 1
    t = P.t_critical(alpha, df)
    half = t * se
    return {"mean": m, "se": se, "t": t, "df": df, "half": half,
            "low": m - half, "high": m + half}


def welch(x, y, alpha=0.05):
    """Welch's unequal-variance t-test plus the interval for mean(x) - mean(y)."""
    n1, n2 = len(x), len(y)
    if n1 < 2 or n2 < 2:
        return None
    v1, v2 = variance(x), variance(y)
    se = math.sqrt(v1 / n1 + v2 / n2)
    diff = mean(x) - mean(y)
    if se == 0:
        return {"diff": diff, "t": float("inf") if diff else 0.0, "df": n1 + n2 - 2,
                "p": 0.0 if diff else 1.0, "se": 0.0, "half": 0.0,
                "low": diff, "high": diff}
    t = diff / se
    df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    half = P.t_critical(alpha, df) * se
    return {"diff": diff, "t": t, "df": df, "p": P.t_two_sided_p(t, df), "se": se,
            "half": half, "low": diff - half, "high": diff + half}


def cohen_d(x, y):
    """Standardised difference: the gap measured in standard deviations."""
    n1, n2 = len(x), len(y)
    if n1 < 2 or n2 < 2:
        return None
    s1, s2 = variance(x), variance(y)
    pooled = ((n1 - 1) * s1 + (n2 - 1) * s2) / float(n1 + n2 - 2)
    if pooled <= 0:
        return None
    return (mean(x) - mean(y)) / math.sqrt(pooled)


def hodges_lehmann(x, y):
    """Median of all pairwise differences: a difference that ignores outliers."""
    diffs = [a - b for a in x for b in y]
    return median(diffs) if diffs else None


def mde_two_sample(sigma, n, alpha=0.05, power=0.8):
    """Smallest real difference this many points could detect."""
    if n < 2 or sigma is None or sigma <= 0:
        return None
    z = P.norm_ppf(1 - alpha / 2.0) + P.norm_ppf(power)
    return z * sigma * math.sqrt(2.0 / n)


def required_n_two_sample(sigma, delta, alpha=0.05, power=0.8):
    """Points per group needed to call a difference of delta real."""
    if not delta or sigma is None or sigma <= 0:
        return None
    z = P.norm_ppf(1 - alpha / 2.0) + P.norm_ppf(power)
    return int(math.ceil(2.0 * (z * sigma / float(delta)) ** 2))


def mde_one_sample(sigma, n, alpha=0.05, power=0.8):
    """Smallest real difference from a level that n points could detect."""
    if n < 2 or sigma is None or sigma <= 0:
        return None
    z = P.norm_ppf(1 - alpha / 2.0) + P.norm_ppf(power)
    return z * sigma / math.sqrt(n)


def required_n_one_sample(sigma, delta, alpha=0.05, power=0.8):
    if not delta or sigma is None or sigma <= 0:
        return None
    z = P.norm_ppf(1 - alpha / 2.0) + P.norm_ppf(power)
    return int(math.ceil((z * sigma / float(delta)) ** 2))


def required_n_proportion(p, delta, alpha=0.05, power=0.8):
    """Trials per group to tell a proportion p from p+delta."""
    if not delta or not (0.0 < p < 1.0):
        return None
    q = min(max(p + delta, 1e-9), 1 - 1e-9)
    z1 = P.norm_ppf(1 - alpha / 2.0)
    z2 = P.norm_ppf(power)
    num = z1 * math.sqrt(2 * p * (1 - p)) + z2 * math.sqrt(p * (1 - p) + q * (1 - q))
    return int(math.ceil((num / float(delta)) ** 2))


def modified_z(value, x):
    """Iglewicz-Hoaglin modified z-score: 0.6745 (x - median) / MAD.

    The 0.6745 is the normal quartile constant, not a threshold. The threshold
    that uses it is printed with the number.
    """
    m = median(x)
    md = mad(x)
    if not md:
        return None
    return 0.6745 * (value - m) / md


def rank_of(value, x):
    """(how many of x are strictly below value, plus one, total count)."""
    return sum(1 for v in x if v < value) + 1, len(x)


def largest_is_unusual_p(n):
    """Two-sided probability that one fresh value lands at either end of n+1.

    Under exchangeability that chance is 2/(n+1). That is the whole assumption
    and it needs no distribution.
    """
    return min(1.0, 2.0 / (n + 1))
