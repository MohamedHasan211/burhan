"""Every command, run the way he would run it, in a fresh home.

The menu in run.bat is parsed and each command it calls is executed, so a menu
item that points at a command which does not work fails here rather than on his
screen.
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
BURHAN = os.path.join(TOOL, "burhan.py")


def run(args, home, extra_env=None, expect=0):
    env = dict(os.environ)
    env["BURHAN_HOME"] = home
    env["PYTHONIOENCODING"] = "utf-8"
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run([sys.executable, BURHAN] + args, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
    output = proc.stdout.decode("utf-8", "replace")
    if expect is not None and proc.returncode != expect:
        raise AssertionError("burhan %s exited %d\n%s" % (" ".join(args),
                                                          proc.returncode, output[-2500:]))
    return proc.returncode, output


class Cli(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="burhan-cli-")
        self.data = os.path.join(self.home, "burhan.json")

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def add_sample(self, days=10, start=1):
        for i in range(days):
            day = start + i
            run(["add", "--date", "2026-12-%02d" % day, "--platform", "tiktok",
                 "--set", "reach=%d" % (1800 + i * 90),
                 "--set", "likes=%d" % (36 + i * 2),
                 "--set", "comments=5", "--set", "saves=9", "--set", "shares=3",
                 "--set", "followers=%d" % (1700 + i * 10),
                 "--set", "sessions=%d" % (120 + i * 5),
                 "--set", "bookings=%d" % (4 + i % 3),
                 "--set", "revenue=%d" % (2400 + i * 120)], self.home)

    def test_version(self):
        _, out = run(["version"], self.home)
        self.assertIn("burhan", out)

    def test_add_records_a_source(self):
        run(["add", "--date", "2026-12-01", "--set", "reach=2200"], self.home)
        _, out = run(["list"], self.home)
        self.assertIn("2,200", out)
        self.assertIn("typed on", out)

    def test_add_rejects_a_bad_date(self):
        code, out = run(["add", "--date", "01/12/2026", "--set", "reach=1"], self.home,
                        expect=1)
        self.assertIn("YYYY-MM-DD", out)

    def test_add_rejects_a_bad_number(self):
        code, out = run(["add", "--set", "reach=lots"], self.home, expect=1)
        self.assertIn("not a number", out)

    def test_add_without_numbers_explains_itself(self):
        code, out = run(["add"], self.home, expect=1)
        self.assertIn("no numbers given", out)

    def test_every_read_command_runs(self):
        self.add_sample()
        for args in (["list"], ["series"], ["show", "--metric", "reach"],
                     ["judge", "--metric", "reach"], ["judge", "--all"],
                     ["trend", "--metric", "reach"], ["ratio", "--key", "engagement_rate"],
                     ["ratio", "--key", "booking_rate"]):
            with self.subTest(command=args[0]):
                run(args, self.home)

    def test_point_answers_for_a_value_he_asks_about(self):
        self.add_sample()
        _, out = run(["point", "--metric", "reach", "--value", "99999"], self.home)
        self.assertIn("decided", out)
        _, out = run(["point", "--metric", "reach", "--value", "2160"], self.home)
        self.assertIn("inside the noise", out)

    def test_compare_splits_on_the_date(self):
        self.add_sample()
        _, out = run(["compare", "--metric", "reach", "--cut", "2026-12-06"], self.home)
        self.assertIn("minus", out)
        self.assertIn("not a trend", out)

    def test_report_writes_a_file_and_checks_itself(self):
        self.add_sample()
        out_path = os.path.join(self.home, "r.html")
        _, out = run(["report", "--out", out_path], self.home)
        self.assertTrue(os.path.isfile(out_path))
        with open(out_path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("Every calculation on this page", text)
        self.assertNotIn("<script", text.lower())
        self.assertNotIn("carry no calculation", out)

    def test_import_and_ingest_read_a_csv_once(self):
        folder = os.path.join(self.home, "exports")
        os.makedirs(folder)
        path = os.path.join(folder, "export.csv")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("date,platform,reach,likes\n2026-12-01,tiktok,2200,40\n"
                     "2026-12-02,tiktok,2300,44\n")
        _, out = run(["ingest", "--dir", folder], self.home)
        self.assertIn("2 record(s)", out)
        _, out = run(["ingest", "--dir", folder], self.home)
        self.assertIn("already read", out)
        _, out = run(["list"], self.home)
        self.assertEqual(out.count("tiktok"), 2)

    def test_export_and_import_json(self):
        self.add_sample(days=3)
        out_path = os.path.join(self.home, "copy.json")
        run(["export", "--out", out_path], self.home)
        other = tempfile.mkdtemp(prefix="burhan-other-")
        try:
            _, out = run(["import", "--json", out_path], other)
            self.assertIn("added 3 record(s)", out)
        finally:
            shutil.rmtree(other, ignore_errors=True)

    def test_settings_change_the_level(self):
        _, out = run(["settings", "--alpha", "0.01", "--power", "0.9"], self.home)
        self.assertIn("0.01", out)
        _, out = run(["settings"], self.home)
        self.assertIn("0.01", out)
        code, out = run(["settings", "--alpha", "5"], self.home, expect=1)
        self.assertIn("between 0 and 1", out)

    def test_demo_is_labelled_and_separate(self):
        _, out = run(["demo"], self.home)
        self.assertIn("demo report", out)
        report = os.path.join(self.home, "demo", "demo-report.html")
        self.assertTrue(os.path.isfile(report))
        with open(report, encoding="utf-8") as fh:
            self.assertIn("not his numbers", fh.read())
        self.assertFalse(os.path.isfile(self.data),
                         "demo must not write his data file")

    def test_doctor_runs_without_network(self):
        _, out = run(["doctor", "--offline"], self.home)
        self.assertIn("data file", out)
        self.assertIn("alpha", out)

    def test_selftest_passes(self):
        _, out = run(["selftest", "--quiet"], self.home)
        self.assertRegex(out, r"self-test: (\d+) of \1 passed")

    def test_menu_in_run_bat_only_calls_working_commands(self):
        with open(os.path.join(TOOL, "run.bat"), encoding="utf-8") as fh:
            text = fh.read()
        commands = set(re.findall(r"burhan\.py\s+([a-z]+)", text))
        self.assertTrue(commands)
        for command in sorted(commands):
            with self.subTest(command=command):
                # every menu item's command must at least parse and describe itself
                code, out = run([command, "--help"], self.home, expect=0)
                self.assertIn("usage", out.lower())


if __name__ == "__main__":
    unittest.main()
