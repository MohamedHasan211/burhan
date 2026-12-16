"""burhan_prob -- the distributions the judgments rest on.

Nothing here invents a threshold. The two conventions a statistical judgment
needs (the significance level alpha and the power) are passed in from outside
and printed next to the number that used them, labelled as conventions.

Every function has a test in tests/test_prob.py against a value known
independently of this code: a published table value, an exact combinatoric
count, or an identity.
"""
import math

# ---------------------------------------------------------------- normal


def norm_cdf(x):
    """Standard normal CDF. Phi(x) = (1 + erf(x/sqrt 2)) / 2."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def norm_pdf(x):
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def norm_ppf(p):
    """Inverse standard normal CDF (Acklam's rational approximation, refined).

    Accurate to about 1e-12 after one Halley step, which is far past what a
    screen with three decimals needs.
    """
    if p <= 0.0:
        return -float("inf")
    if p >= 1.0:
        return float("inf")
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    p_low = 0.02425
    p_high = 1.0 - p_low
    if p < p_low:
        q = math.sqrt(-2.0 * math.log(p))
        x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    elif p <= p_high:
        q = p - 0.5
        r = q * q
        x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
            (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
    else:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    # one Halley refinement against our own CDF
    e = norm_cdf(x) - p
    u = e * math.sqrt(2.0 * math.pi) * math.exp(x * x / 2.0)
    return x - u / (1.0 + x * u / 2.0)


def norm_two_sided_p(z):
    """Two-sided p for a z statistic: 2 * (1 - Phi(|z|))."""
    return 2.0 * (1.0 - norm_cdf(abs(z)))


# ------------------------------------------------------- incomplete beta


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta (Lentz's method)."""
    max_it, eps, fpmin = 300, 3e-16, 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_it + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def betai(a, b, x):
    """Regularised incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def beta_ppf(p, a, b, lo=0.0, hi=1.0):
    """Inverse of betai in x, by bisection. Monotone, so bisection cannot lie."""
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if betai(a, b, mid) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12:
            break
    return 0.5 * (lo + hi)


# ---------------------------------------------------------- student t


def t_cdf(t, df):
    """CDF of Student's t.

    P(T <= t) = 1 - I_x(df/2, 1/2)/2 with x = df/(df+t^2), for t > 0.
    """
    if df <= 0:
        raise ValueError("df must be positive")
    x = df / (df + t * t)
    tail = 0.5 * betai(df / 2.0, 0.5, x)
    return 1.0 - tail if t > 0 else tail


def t_two_sided_p(t, df):
    return 2.0 * (1.0 - t_cdf(abs(t), df))


def t_ppf(p, df, lo=-1e4, hi=1e4):
    """Inverse t CDF by bisection: the value a table would give."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must be between 0 and 1")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-10:
            break
    return 0.5 * (lo + hi)


def t_critical(alpha, df):
    """The two-sided critical value: the t that leaves alpha/2 in each tail."""
    return t_ppf(1.0 - alpha / 2.0, df)


# ------------------------------------------------------------ binomial


def binom_pmf(k, n, p):
    if k < 0 or k > n:
        return 0.0
    if p <= 0.0:
        return 1.0 if k == 0 else 0.0
    if p >= 1.0:
        return 1.0 if k == n else 0.0
    log_coef = math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
    return math.exp(log_coef + k * math.log(p) + (n - k) * math.log1p(-p))


def binom_cdf(k, n, p):
    return sum(binom_pmf(i, n, p) for i in range(0, k + 1))


def binom_test_greater(k, n, p):
    """P(X >= k) when X ~ Binomial(n, p)."""
    return max(0.0, min(1.0, 1.0 - binom_cdf(k - 1, n, p)))


def binom_test_two_sided(k, n, p):
    """Exact two-sided p: the total probability of every outcome at least as unlikely.

    This is the method R's binom.test uses: sum the pmf of all k' whose pmf is no
    larger than the observed one.
    """
    obs = binom_pmf(k, n, p)
    tol = obs * 1e-9 + 1e-15
    total = 0.0
    for i in range(0, n + 1):
        pm = binom_pmf(i, n, p)
        if pm <= obs + tol:
            total += pm
    return max(0.0, min(1.0, total))


def binom_sf_floor(n, p):
    """The smallest two-sided p any single outcome of Binomial(n, p) can reach.

    Used to say "with n this small, no value could ever be decided" as arithmetic
    instead of as an opinion.
    """
    return min(binom_test_two_sided(k, n, p) for k in range(0, n + 1))


# ------------------------------------------------------------- poisson


def poisson_pmf(k, lam):
    if k < 0:
        return 0.0
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam + k * math.log(lam) - math.lgamma(k + 1))


def poisson_test_greater(k, lam):
    """P(X >= k) for X ~ Poisson(lam)."""
    if k <= 0:
        return 1.0
    total = 0.0
    for i in range(0, k):
        total += poisson_pmf(i, lam)
    return max(0.0, min(1.0, 1.0 - total))


def poisson_test_two_sided(k, lam):
    """Two-sided exact Poisson test, same small-p-value method as the binomial one."""
    obs = poisson_pmf(k, lam)
    total = 0.0
    upper = int(lam + 20.0 * math.sqrt(lam + 1.0) + 40)
    for i in range(0, max(upper, k + 10)):
        pm = poisson_pmf(i, lam)
        if pm <= obs * (1 + 1e-9) + 1e-15:
            total += pm
    return max(0.0, min(1.0, total))


# ----------------------------------------------------------- proportion


def wilson_interval(k, n, z):
    """Wilson score interval for a proportion. Returns (low, high, centre)."""
    if n <= 0:
        return (0.0, 1.0, 0.0)
    p = min(1.0, max(0.0, float(k) / n))
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt(p * (1.0 - p) / n + z2 / (4.0 * n * n))) / denom
    return (max(0.0, centre - half), min(1.0, centre + half), centre)


def clopper_pearson(k, n, alpha):
    """Exact (Clopper-Pearson) interval for a proportion, from beta quantiles."""
    if n <= 0:
        return (0.0, 1.0)
    low = 0.0 if k == 0 else beta_ppf(alpha / 2.0, k, n - k + 1)
    high = 1.0 if k == n else beta_ppf(1.0 - alpha / 2.0, k + 1, n - k)
    return (low, high)


def required_n_precision(z, p, half_width):
    """How many trials to estimate a proportion to +-half_width at that z.

    n = z^2 p(1-p) / half_width^2  -- the textbook normal-approximation answer.
    """
    if half_width <= 0:
        raise ValueError("half width must be positive")
    return int(math.ceil(z * z * p * (1.0 - p) / (half_width * half_width)))


# --------------------------------------------------------------- 2x2


def fisher_exact(a, b, c, d):
    """Fisher's exact test on [[a,b],[c,d]], two-sided by the small-p-value method.

    Integer combinatorics throughout, so the result is exact rather than summed
    in floating point.
    """
    n1, n2 = a + b, c + d
    m1 = a + c
    n = n1 + n2
    if n1 == 0 or n2 == 0 or m1 == 0 or m1 == n:
        return 1.0

    def numer(x):
        return math.comb(n1, x) * math.comb(n2, m1 - x)

    obs = numer(a)
    lo = max(0, m1 - n2)
    hi = min(n1, m1)
    total = 0
    for x in range(lo, hi + 1):
        if numer(x) <= obs:
            total += numer(x)
    return float(total) / float(math.comb(n, m1))


# ------------------------------------------------------- rank tests


def _rank_sum_counts(n1, n2):
    """Number of ways to give n1 of the n1+n2 ranks to group 1, by rank sum."""
    n = n1 + n2
    counts = [[0] * (n * (n + 1) // 2 + 1) for _ in range(n1 + 1)]
    counts[0][0] = 1
    for rank in range(1, n + 1):
        for j in range(min(rank, n1), 0, -1):
            row = counts[j]
            prev = counts[j - 1]
            for s in range(len(row) - 1, rank - 1, -1):
                if prev[s - rank]:
                    row[s] += prev[s - rank]
    return counts[n1]


def mann_whitney_exact(x, y):
    """Exact Mann-Whitney p (no ties). Returns (U, p, exact_ok).

    Two-sided p here is twice the smaller tail, the same convention R's
    wilcox.test uses, so a reader checking the number in another program gets
    the same answer. The convention is printed with the number in the report.
    """
    n1, n2 = len(x), len(y)
    if n1 == 0 or n2 == 0:
        return (0.0, 1.0, False)
    combined = sorted([(v, 0) for v in x] + [(v, 1) for v in y])
    for i in range(1, len(combined)):
        if combined[i][0] == combined[i - 1][0]:
            return (None, None, False)  # ties: caller uses the normal approximation
    r1 = 0
    for i, (v, g) in enumerate(combined):
        if g == 0:
            r1 += i + 1
    u1 = r1 - n1 * (n1 + 1) / 2.0
    counts = _rank_sum_counts(n1, n2)
    total = float(math.comb(n1 + n2, n1))
    lower = sum(counts[s] for s in range(0, int(round(r1)) + 1)) / total
    upper = sum(counts[s] for s in range(int(round(r1)), len(counts))) / total
    p = min(1.0, 2.0 * min(lower, upper))
    return (u1, p, True)


def mann_whitney_z(x, y):
    """Normal approximation with tie and continuity correction: (U, z, p)."""
    n1, n2 = len(x), len(y)
    n = n1 + n2
    combined = sorted([(v, 0) for v in x] + [(v, 1) for v in y])
    ranks = [0.0] * n
    i = 0
    tie_term = 0.0
    while i < n:
        j = i
        while j + 1 < n and combined[j + 1][0] == combined[i][0]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[k] = avg
        t = j - i + 1
        if t > 1:
            tie_term += t * t * t - t
        i = j + 1
    r1 = sum(ranks[i] for i in range(n) if combined[i][1] == 0)
    u1 = r1 - n1 * (n1 + 1) / 2.0
    mean_u = n1 * n2 / 2.0
    var_u = (n1 * n2 / 12.0) * ((n + 1) - tie_term / float(n * (n - 1)))
    if var_u <= 0:
        return (u1, 0.0, 1.0)
    diff = u1 - mean_u
    z = (diff - (0.5 if diff > 0 else -0.5)) / math.sqrt(var_u)
    return (u1, z, norm_two_sided_p(z))


def mann_whitney_min_p(n1, n2):
    """The smallest two-sided exact p this test can produce at these sizes.

    2 / C(n1+n2, n1): both extreme arrangements. Below the alpha you chose, no
    data of this size can ever be decided, and that is arithmetic, not opinion.
    """
    return min(1.0, 2.0 / float(math.comb(n1 + n2, n1)))
