"""burhan_ratio -- the ratios that mean something in his work, each with its own formula.

A ratio is only computed when both of its parts are present in the same record.
Nothing is filled in from a neighbouring day and nothing is estimated.
"""

RATIOS = {
    "engagement_rate": {
        "label": "Engagement rate",
        "num": ["likes", "comments", "shares", "saves"],
        "den": "reach",
        "formula": "(likes + comments + shares + saves) / reach",
        "kind": "proportion",
        "unit": "%",
        "note": "Counts only what the platform reports on that post. A save and a "
                "share are not weighted differently, because weighting them would "
                "be my judgement rather than a measurement.",
    },
    "save_rate": {
        "label": "Save rate",
        "num": ["saves"],
        "den": "reach",
        "formula": "saves / reach",
        "kind": "proportion",
        "unit": "%",
        "note": "",
    },
    "share_rate": {
        "label": "Share rate",
        "num": ["shares"],
        "den": "reach",
        "formula": "shares / reach",
        "kind": "proportion",
        "unit": "%",
        "note": "",
    },
    "reach_per_follower": {
        "label": "Reach per follower",
        "num": ["reach"],
        "den": "followers",
        "formula": "reach / followers",
        "kind": "ratio",
        "unit": "x",
        "note": "Above 1 means the post reached more accounts than he has followers, "
                "which only happens through sharing or recommendation.",
    },
    "booking_rate": {
        "label": "Booking rate",
        "num": ["bookings"],
        "den": "sessions",
        "formula": "bookings / sessions",
        "kind": "proportion",
        "unit": "%",
        "note": "",
    },
    "revenue_per_booking": {
        "label": "Revenue per booking",
        "num": ["revenue"],
        "den": "bookings",
        "formula": "revenue / bookings",
        "kind": "ratio",
        "unit": "",
        "note": "",
    },
    "cost_per_booking": {
        "label": "Cost per booking",
        "num": ["spend"],
        "den": "bookings",
        "formula": "spend / bookings",
        "kind": "ratio",
        "unit": "",
        "note": "",
    },
}


def value_for(key, values):
    """(value, numerator, denominator) for one record, or None if a part is missing."""
    spec = RATIOS.get(key)
    if not spec:
        return None
    nums = [values.get(m) for m in spec["num"]]
    den = values.get(spec["den"])
    if den is None or den == 0 or any(v is None for v in nums):
        return None
    num = float(sum(nums))
    if spec["kind"] == "proportion":
        return (num / float(den), num, float(den))
    return (num / float(den), num, float(den))


def applicable(values):
    """Which ratios this record can support, in registry order."""
    return [k for k in RATIOS if value_for(k, values)]


def parts_text(key):
    spec = RATIOS[key]
    return " + ".join(spec["num"]), spec["den"]
