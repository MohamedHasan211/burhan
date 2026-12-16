"""burhan_calc -- a number and its arithmetic, held together.

Every number Burhan shows is built here: the formula, the formula with his
numbers substituted into it, the intermediate steps, and where each input came
from. Nothing is printed without one of those, and the self-test at the end of
every report checks that the screen obeys this.
"""


def fmt(value, digits=3, fixed=False):
    """Format the way the report shows it: thousands separators, no invented precision.

    fixed=False trims trailing zeros, because 80 and 80.00 mean the same thing and the
    shorter one reads better. fixed=True keeps them, for the numbers whose decimals were
    chosen deliberately: a slope beside its own interval must carry the same decimals as
    the interval's ends, and a zero that was chosen is part of the number.
    """
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, str):
        return value
    if isinstance(value, int):
        return "{:,}".format(value)
    if digits is None:
        return repr(float(value))
    if value != value:  # NaN
        return "n/a"
    if abs(value) >= 1e12 or (value != 0 and abs(value) < 1e-6):
        return "{:.3e}".format(value)
    text = "{:,.{d}f}".format(float(value), d=digits)
    if "." in text and not fixed:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


class Calc(object):
    """One displayed number and the arithmetic behind it.

    label        what the number is called
    formula      the formula in symbols
    substituted  the same formula with his numbers in it
    steps        [(what, expression, value)] the arithmetic in between
    inputs       [(name, value, source)] where every input came from
    note         an assumption or a warning that belongs to this number
    """

    def __init__(self, label, formula, substituted="", steps=None, inputs=None,
                 note="", digits=3, unit="", symbol="", group="", fixed=False):
        self.id = None
        self.label = label
        self.formula = formula
        self.substituted = substituted
        self.steps = list(steps or [])
        self.inputs = list(inputs or [])
        self.note = note
        self.digits = digits
        self.unit = unit
        self.symbol = symbol
        self.group = group
        self.fixed = fixed
        self.value = None

    def set(self, value):
        self.value = value
        return self

    def text(self):
        return fmt(self.value, self.digits, fixed=self.fixed)

    def with_unit(self):
        if self.unit and self.value is not None and not isinstance(self.value, str):
            if self.unit == "%":
                return "%s%%" % self.text()
            return "%s %s" % (self.text(), self.unit)
        return self.text()

    def as_dict(self):
        return {
            "id": self.id,
            "label": self.label,
            "symbol": self.symbol,
            "formula": self.formula,
            "substituted": self.substituted,
            "steps": [{"label": s[0], "expr": s[1], "value": s[2]} for s in self.steps],
            "inputs": [{"name": i[0], "value": i[1], "source": i[2]} for i in self.inputs],
            "note": self.note,
            "digits": self.digits,
            "fixed": self.fixed,
            "unit": self.unit,
            "group": self.group,
            "value": self.value,
            "text": self.text(),
        }


class Book(object):
    """Every number a run produced, in the order it was produced."""

    def __init__(self, mode="html"):
        self.calcs = []
        self._by_id = {}
        self.mode = mode

    def add(self, calc):
        calc.id = "c%d" % (len(self.calcs) + 1)
        self.calcs.append(calc)
        self._by_id[calc.id] = calc
        return calc.id

    def make(self, value, label, formula, **kwargs):
        """Add a calc and return its id. The short way for one-liners."""
        calc = Calc(label, formula, **kwargs)
        calc.set(value)
        return self.add(calc)

    def get(self, calc_id):
        return self._by_id[calc_id]

    def value(self, calc_id):
        return self._by_id[calc_id].value

    def text(self, calc_id):
        return self._by_id[calc_id].text()

    def plain(self, calc_id):
        """Console block: the number, then the arithmetic underneath it."""
        calc = self._by_id[calc_id]
        lines = ["  %s: %s" % (calc.label, calc.with_unit())]
        lines.append("    formula: %s" % calc.formula)
        if calc.substituted:
            lines.append("           = %s" % calc.substituted)
        for step in calc.steps:
            lines.append("    - %s: %s = %s" % (step[0], step[1], step[2]))
        for name, value, source in calc.inputs:
            lines.append("    <- %s = %s (%s)" % (name, value, source))
        if calc.note:
            lines.append("    note: %s" % calc.note)
        return "\n".join(lines)

    def span(self, calc_id):
        """A number that carries its calculation: a link in HTML, plain text on the console."""
        calc = self._by_id[calc_id]
        if self.mode == "text":
            return calc.with_unit()
        return '<a class="n" data-c="%s" href="#%s">%s</a>' % (
            calc.id, calc.id, calc.with_unit())

    def span_text(self, calc_id, text):
        """Any text shown under a calculation's authority (a table cell, a count)."""
        calc = self._by_id[calc_id]
        if self.mode == "text":
            return text
        return '<a class="n" data-c="%s" href="#%s">%s</a>' % (calc.id, calc.id, text)

    def as_list(self):
        return [c.as_dict() for c in self.calcs]

    def __len__(self):
        return len(self.calcs)
