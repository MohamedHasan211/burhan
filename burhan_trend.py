"""burhan_trend -- is there a direction, how steep, and how much of it is noise.

Least squares for the line and its interval, Theil-Sen for a slope that ignores
outliers, Mann-Kendall for a trend test that does not assume a shape, and
compound growth for a rate that means something over time.
"""
import itertools
import math

import burhan_prob as P


def ols(x, y):
    """Ordinary least squares on y = a + b x."""
    n = len(x)
    if n < 3 or len(y) != n:
        return None
    xbar = sum(x) / float(n)
    ybar = sum(y) / float(n)
    sxx = sum((v - xbar) ** 2 for v in x)
    if sxx == 0:
        return None
    sxy = sum((x[i] - xbar) * (y[i] - ybar) for i in range(n))
    slope = sxy / sxx
    intercept = ybar - slope * xbar
    fitted = [intercept + slope * v for v in x]
    sse = sum((y[i] - fitted[i]) ** 2 for i in range(n))
    sst = sum((v - ybar) ** 2 for v in y)
    df = n - 2
    se_resid = math.sqrt(sse / df) if df > 0 else None
    se_slope = se_resid / math.sqrt(sxx) if se_resid else None
    t = slope / se_slope if se_slope else None
    p = P.t_two_sided_p(t, df) if t is not None else None
    r2 = 1.0 - sse / sst if sst else None
    return {"slope": slope, "intercept": intercept, "se_slope": se_slope, "t": t,
            "p": p, "r2": r2, "se_resid": se_resid, "n": n, "sxx": sxx,
            "xbar": xbar, "df": df, "sse": sse, "sst": sst}


def prediction_interval(fit, x0, alpha=0.05):
    """Interval for a single future point at x0, not for the line's mean."""
    if not fit or fit["se_resid"] is None:
        return None
    n = fit["n"]
    yhat = fit["intercept"] + fit["slope"] * x0
    t = P.t_critical(alpha, n - 2)
    spread = fit["se_resid"] * math.sqrt(1.0 + 1.0 / n + (x0 - fit["xbar"]) ** 2 / fit["sxx"])
    return {"yhat": yhat, "half": t * spread, "low": yhat - t * spread,
            "high": yhat + t * spread, "t": t}


def median_of(values):
    s = sorted(values)
    n = len(s)
    if n == 0:
        return None
    mid = n // 2
    if n % 2:
        return float(s[mid])
    return 0.5 * (s[mid - 1] + s[mid])


def theil_sen(x, y):
    """Median of all pairwise slopes, with Sen's interval for it."""
    n = len(x)
    if n < 3:
        return None
    slopes = []
    for i in range(n):
        for j in range(i + 1, n):
            dx = x[j] - x[i]
            if dx:
                slopes.append((y[j] - y[i]) / float(dx))
    if not slopes:
        return None
    slopes.sort()
    slope = median_of(slopes)
    intercept = median_of([y[i] - slope * x[i] for i in range(n)])
    mk = mann_kendall(y)
    if not mk or not mk["var"]:
        return {"slope": slope, "intercept": intercept, "low": None,
                "high": None, "pairs": len(slopes)}
    z = P.norm_ppf(0.975)
    c = z * math.sqrt(mk["var"])
    total = len(slopes)
    m1 = int(math.floor((total - c) / 2.0))
    m2 = int(math.ceil((total + c) / 2.0))
    m1 = min(max(m1, 0), total - 1)
    m2 = min(max(m2, 0), total - 1)
    return {"slope": slope, "intercept": intercept,
            "low": slopes[m1], "high": slopes[m2], "pairs": total}


def mann_kendall(y):
    """Mann-Kendall trend test with the tie correction."""
    n = len(y)
    if n < 3:
        return None
    s = 0
    for i in range(n - 1):
        for j in range(i + 1, n):
            d = y[j] - y[i]
            s += 1 if d > 0 else (-1 if d < 0 else 0)
    var = n * (n - 1) * (2 * n + 5) / 18.0
    ties = {}
    for v in y:
        ties[v] = ties.get(v, 0) + 1
    tie_term = 0.0
    for count in ties.values():
        if count > 1:
            tie_term += count * (count - 1) * (2 * count + 5)
    var -= tie_term / 18.0
    if var <= 0:
        z = 0.0
    elif s > 0:
        z = (s - 1) / math.sqrt(var)
    elif s < 0:
        z = (s + 1) / math.sqrt(var)
    else:
        z = 0.0
    p = P.norm_two_sided_p(z)
    exact = mann_kendall_exact_p(y) if n <= 7 else None
    return {"s": s, "var": var, "z": z, "p": p, "exact_p": exact, "n": n,
            "tau": s / (0.5 * n * (n - 1)) if n > 1 else None}


def mann_kendall_exact_p(y):
    """Exact two-sided p for Mann-Kendall by counting every arrangement (n <= 7)."""
    n = len(y)
    if n > 7:
        return None
    observed = 0
    for i in range(n - 1):
        for j in range(i + 1, n):
            d = y[j] - y[i]
            observed += 1 if d > 0 else (-1 if d < 0 else 0)
    count_at_least = 0
    total = 0
    for perm in itertools.permutations(range(n)):
        s = 0
        for i in range(n - 1):
            for j in range(i + 1, n):
                d = y[perm[j]] - y[perm[i]]
                s += 1 if d > 0 else (-1 if d < 0 else 0)
        total += 1
        if abs(s) >= abs(observed):
            count_at_least += 1
    return count_at_least / float(total)


def cagr(first, last, periods):
    """Compound growth per period, as a fraction: (last/first)^(1/periods) - 1."""
    if first is None or last is None or periods <= 0 or first <= 0 or last <= 0:
        return None
    return (last / float(first)) ** (1.0 / periods) - 1.0


def doubling_periods(growth):
    """How many periods to double at that compound growth: ln2 / ln(1+g)."""
    if growth is None or growth <= 0:
        return None
    return math.log(2.0) / math.log(1.0 + growth)


def log_slope(x, y):
    """Theil-Sen slope of ln(y): the growth rate per period, robust to outliers."""
    if any(v is None or v <= 0 for v in y):
        return None
    return theil_sen(x, [math.log(v) for v in y])
