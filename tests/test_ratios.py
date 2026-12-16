"""The rates: what they are, and what they are not allowed to claim.

The top of a rate is a count of actions and the bottom a count of accounts, so one
person can be counted several times in the top. A rate can therefore pass one hundred
per cent, it is not a probability, and no binomial or t interval may be printed for it.
These tests read the card's own words, not the objects behind them.
"""
import os
import re
import shutil
import tempfile
import unittest

import burhan_calc as C
import burhan_judge as J
import burhan_store as ST


def store_with(rows):
    folder = tempfile.mkdtemp(prefix="burhan-rates-")
    store = ST.Store(os.path.join(folder, "burhan.json")).load()
    for date, platform, values in rows:
        store.add_row(date, platform, values, source="test")
    return store, folder


def card_text(card):
    parts = [card["headline"], card["detail"], card["what_would_change"]]
    parts += card["caveats"]
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", " ".join(parts)))


class Rates(unittest.TestCase):
    def tearDown(self):
        pass

    def build(self, rows, key="save_rate"):
        store, folder = store_with(rows)
        self.addCleanup(shutil.rmtree, folder, True)
        book = C.Book(mode="html")
        return J.ratio(store, key, book, 0.05, 0.8), book

    def test_a_rate_above_one_hundred_per_cent_is_a_number_not_an_error(self):
        # saves 25 against reach 10 is not a share of people; it is a rate above one.
        card, _ = self.build([("2026-12-01", "tiktok", {"reach": 10, "saves": 25})])
        text = card_text(card)
        self.assertEqual(card["state"], "measured")
        self.assertIn("250.00", text)
        self.assertIn("above one hundred per cent", text)

    def test_no_binomial_interval_is_printed_for_an_event_rate(self):
        card, _ = self.build([("2026-12-%02d" % (i + 1), "tiktok",
                               {"reach": 2000 + i * 50, "saves": 20 + i})
                              for i in range(6)])
        text = card_text(card)
        for word in ("Wilson", "Clopper", "proportion", "successes"):
            self.assertNotIn(word, text, "the card claims %s for an event rate" % word)
        self.assertIn("no sampling model is claimed", text)
        self.assertIn("from", text)  # the per-record spread is still stated

    def test_a_missing_part_is_counted_not_turned_into_zero(self):
        rows = [("2026-12-01", "tiktok", {"reach": 2000, "saves": 40}),
                ("2026-12-02", "tiktok", {"saves": 30}),
                ("2026-12-03", "tiktok", {"reach": 2100})]
        card, _ = self.build(rows)
        text = card_text(card)
        self.assertEqual(card["state"], "measured")
        self.assertIn("Left out", text)
        self.assertIn("2 records", text)
        self.assertIn("not a zero", text)

    def test_nothing_is_computed_when_no_record_carries_both_parts(self):
        card, _ = self.build([("2026-12-01", "tiktok", {"saves": 30}),
                              ("2026-12-02", "tiktok", {"reach": 2000})])
        text = card_text(card)
        self.assertEqual(card["state"], "impossible")
        self.assertIn("No record carries both parts", text)
        self.assertIn("filled in with zero", text)

    def test_two_platforms_are_never_pooled_into_one_rate(self):
        rows = [("2026-12-%02d" % (i + 1), "tiktok", {"reach": 2000, "saves": 40})
                for i in range(4)]
        rows += [("2026-12-%02d" % (i + 11), "facebook", {"reach": 400, "saves": 40})
                 for i in range(4)]
        card, _ = self.build(rows)
        text = card_text(card)
        self.assertIn("kept apart by platform", card["headline"])
        self.assertIn("tiktok:", text)
        self.assertIn("facebook:", text)
        # the two figures are 2.00% and 10.00%: neither is the pooled 3.33% of the mixture
        self.assertIn("2%", text)
        self.assertIn("10%", text)
        self.assertNotIn("3.33", text)

    def test_two_sources_on_one_platform_are_flagged_not_assumed_equal(self):
        store, folder = store_with([("2026-12-01", "tiktok", {"reach": 2000, "saves": 40}),
                                    ("2026-12-02", "tiktok", {"reach": 2000, "saves": 40})])
        self.addCleanup(shutil.rmtree, folder, True)
        # one record typed by hand, one read from a file, both on tiktok
        store.doc["rows"][0]["source"] = "typed on 2026-12-01 10:00"
        store.doc["rows"][1]["source"] = "csv export.csv line 2, sha256 ab12"
        book = C.Book(mode="html")
        card = J.ratio(store, "save_rate", book, 0.05, 0.8)
        text = card_text(card)
        self.assertIn("do not all come from the same place", text)
        self.assertIn("typed and from a file", text)
        self.assertIn("not evidence that they do", text)


if __name__ == "__main__":
    unittest.main()
