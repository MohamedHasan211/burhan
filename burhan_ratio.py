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
        "kind": "ratio",
        "unit": "%",
        "units": "events per account reached",
        "note": "The top is a count of actions and the bottom a count of accounts: one "
                "person can like, comment, share and save the same post, so this is a "
                "descriptive rate, not a share of people, and it can go above one hundred "
                "per cent.",
    },
    "save_rate": {
        "label": "Save rate",
        "num": ["saves"],
        "den": "reach",
        "formula": "saves / reach",
        "kind": "ratio",
        "unit": "%",
        "units": "saves per account reached",
        "note": "Saves counted against accounts reached: descriptive, and it can go above "
                "one hundred per cent if the two counts came from different places.",
    },
    "share_rate": {
        "label": "Share rate",
        "num": ["shares"],
        "den": "reach",
        "formula": "shares / reach",
        "kind": "ratio",
        "unit": "%",
        "units": "shares per account reached",
        "note": "Shares counted against accounts reached: descriptive, not a share of "
                "people.",
    },
    "reach_per_follower": {
        "label": "Reach per follower",
        "num": ["reach"],
        "den": "followers",
        "formula": "reach / followers",
        "kind": "ratio",
        "unit": "x",
        "note": "Above one means the post reached more accounts than he has followers, "
                "which only happens through sharing or recommendation.",
    },
    "booking_rate": {
        "label": "Booking rate",
        "num": ["bookings"],
        "den": "sessions",
        "formula": "bookings / sessions",
        "kind": "ratio",
        "unit": "%",
        "units": "bookings per session",
        "note": "A session is a visit and a booking is a completed one: descriptive, and "
                "only as comparable as his own definition of a session.",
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
