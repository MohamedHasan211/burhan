"""A series is judged per platform, never pooled across platforms.

Reach on two platforms are two populations with two scales. This file holds the
tool to that: two platforms produce two sets of judgments, each on its own
records, and one comparison card rather than one trend through both.
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
BURHAN = os.path.join(TOOL, "burhan.py")


def run(args, home, expect=0):
    env = dict(os.environ)
    env["BURHAN_HOME"] = home
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run([sys.executable, BURHAN] + args, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=300)
    out = proc.stdout.decode("utf-8", "replace")
    if expect is not None and proc.returncode != expect:
        raise AssertionError("burhan %s exited %d\n%s" % (" ".join(args), proc.returncode,
                                                          out[-2000:]))
    return out


class Platforms(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="burhan-plat-")
        for i in range(10):
            run(["add", "--date", "2026-12-%02d" % (i + 1), "--platform", "tiktok",
                 "--set", "reach=%d" % (1800 + i * 120)], self.home)
        for i in range(4):
            run(["add", "--date", "2026-12-%02d" % (i + 1), "--platform", "facebook",
                 "--set", "reach=%d" % (1600 + i * 10)], self.home)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_each_platform_is_judged_on_its_own_records(self):
        out = run(["judge", "--metric", "reach"], self.home)
        self.assertIn("Reach \u00b7 tiktok", out)
        self.assertIn("Reach \u00b7 facebook", out)
        self.assertIn("across platforms", out)

    def test_the_small_platform_gets_the_impossible_card_not_a_borrowed_trend(self):
        out = run(["judge", "--metric", "reach", "--platform", "facebook"], self.home)
        self.assertIn("impossible with this data", out)
        self.assertIn("cannot decide a trend", out)
        # ten records on one platform and four on the other must not become
        # fourteen records of one trend
        self.assertNotIn("14 records", out)

    def test_the_single_platform_keeps_its_trend(self):
        out = run(["judge", "--metric", "reach", "--platform", "tiktok"], self.home)
        self.assertIn("decided", out)

    def test_the_report_has_a_block_per_platform_and_a_comparison(self):
        path = os.path.join(self.home, "r.html")
        run(["report", "--out", path], self.home)
        with io.open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("Reach \u00b7 tiktok", text)
        self.assertIn("Reach \u00b7 facebook", text)
        self.assertIn("across platforms", text)
        self.assertIn("different populations", text)
        self.assertNotIn("carry no calculation", run(["report", "--out", path], self.home))

    def test_the_report_keeps_the_platforms_apart_and_flags_the_small_one(self):
        path = os.path.join(self.home, "mixed.html")
        run(["report", "--out", path], self.home)
        with io.open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("Reach \u00b7 tiktok", text)
        self.assertIn("Reach \u00b7 facebook", text)
        self.assertIn("Reach across platforms", text)
        # the four-record platform must not borrow the ten-record one's trend
        start = text.index("Reach \u00b7 facebook")
        end = text.index("Reach across platforms")
        block = text[start:end]
        self.assertIn("cannot decide a trend", block)
        self.assertNotIn("Theil-Sen slope is", block)

    def test_a_single_platform_report_has_no_platform_suffix(self):
        run(["add", "--date", "2026-12-20", "--platform", "tiktok", "--set", "saves=3"],
            self.home)
        path = os.path.join(self.home, "one.html")
        run(["report", "--metric", "saves", "--out", path], self.home)
        with io.open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertNotIn("Saves \u00b7 tiktok", text)


if __name__ == "__main__":
    unittest.main()
