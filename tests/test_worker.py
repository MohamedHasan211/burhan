"""The background worker and the screen that reads it.

The work is the folder watch the tool already had, continued with no window. These tests
are about the promises the screen makes: one outcome per row, unknown is a state with a
reason, and a worker that stops says why.
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import burhan_status
import burhan_store as ST
import burhan_worker as W

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)


class Worker(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="burhan-worker-")
        self.home = os.path.join(self.root, "data")
        self.exports = os.path.join(self.root, "exports")
        os.makedirs(self.home)
        os.makedirs(self.exports)
        self.store = ST.Store(os.path.join(self.home, "burhan.json")).load()
        self.store.set_setting("watch_folder", self.exports)
        self.store.set_setting("watch_every", 5)
        self.store.save()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def csv(self, name, rows=2):
        path = os.path.join(self.exports, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("date,platform,reach,likes\n")
            for i in range(rows):
                fh.write("2026-12-%02d,tiktok,%d,%d\n" % (i + 1, 1800 + i * 50, 40 + i))
        return path

    def run_once(self, *extra):
        env = dict(os.environ)
        env["BURHAN_HOME"] = self.home
        proc = subprocess.run([sys.executable, os.path.join(TOOL, "burhan_worker.py"),
                               "--once", "--folder", self.exports] + list(extra),
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=120)
        return proc.returncode, proc.stdout.decode("utf-8", "replace")

    def log(self):
        return burhan_status.read_log(os.path.join(self.home, W.LOG))

    # ---------------------------------------------------------------- the worker
    def test_one_pass_reads_the_folder_and_writes_a_line_per_item(self):
        self.csv("a.csv", 2)
        self.csv("b.csv", 1)
        code, out = self.run_once()
        self.assertEqual(code, 0, out)
        kinds = [line["kind"] for line in self.log()]
        self.assertEqual(kinds[0], "start")
        self.assertEqual(kinds[-1], "stop")
        ends = [line for line in self.log() if line["kind"] == "item-end"]
        self.assertEqual(len(ends), 2, ends)
        self.assertTrue(all(line["outcome"] == "read" for line in ends), ends)
        self.assertEqual(sum(line["records"] for line in ends), 3)
        # the records really landed in the same store the window reads
        store = ST.Store(os.path.join(self.home, "burhan.json")).load()
        self.assertEqual(len(store.rows()), 3)

    def test_a_file_already_read_is_not_queued_again(self):
        """It is not read twice and it is not shown as waiting either: it is simply done.

        The folder is filtered by the sha256 the store already holds, so an old export
        never enters the queue. That is why the screen says every file has been read
        rather than showing a row that says skipped.
        """
        self.csv("a.csv", 1)
        self.run_once()
        code, out = self.run_once()
        self.assertEqual(code, 0, out)
        ends = [line for line in self.log() if line["kind"] == "item-end"]
        self.assertEqual(len(ends), 1, ends)
        state = self.describe()
        self.assertEqual(state["waiting"]["items"], [])
        self.assertIn("already been read", state["waiting"]["sentence"])

    def test_a_bad_file_is_one_failed_row_and_the_worker_keeps_going(self):
        with open(os.path.join(self.exports, "bad.csv"), "wb") as fh:
            fh.write(b"\xff\xfe\x00not a csv at all")
        self.csv("good.csv", 1)
        code, out = self.run_once()
        self.assertEqual(code, 0, out)
        ends = [line for line in self.log() if line["kind"] == "item-end"]
        failed = [line for line in ends if line["outcome"] == "failed"]
        self.assertTrue(failed, ends)
        self.assertTrue(failed[0].get("reason"), "a failed row without a reason")
        self.assertTrue(any(line["outcome"] == "read" for line in ends),
                        "the good file was not read after the bad one")

    def test_a_second_worker_refuses_the_lock_and_says_which_process_has_it(self):
        places = W.paths(self.store)
        with open(places["lock"], "w", encoding="utf-8") as fh:
            json.dump({"pid": os.getpid(), "ts": W.stamp(), "label": "worker"}, fh)
        code, out = self.run_once()
        self.assertEqual(code, 1, out)
        kinds = [line["kind"] for line in self.log()]
        self.assertIn("start-refused", kinds)
        refused = [line for line in self.log() if line["kind"] == "start-refused"][0]
        self.assertIn(str(os.getpid()), refused["reason"])

    # ---------------------------------------------------------------- the screen
    def describe(self):
        return burhan_status.describe(ST.Store(os.path.join(self.home, "burhan.json")).load())

    def test_before_it_ever_runs_the_screen_says_so_instead_of_showing_zeroes(self):
        state = self.describe()
        self.assertEqual(state["worker"]["state"], "unknown")
        self.assertIn("never run here", state["worker"]["sentence"])
        self.assertEqual(state["counts"]["read"], 0)

    def test_a_folder_never_set_is_the_message_not_an_empty_list(self):
        self.store.set_setting("watch_folder", "")
        self.store.save()
        state = self.describe()
        self.assertFalse(state["waiting"]["known"])
        self.assertIn("No folder has been set", state["waiting"]["sentence"])

    def test_a_folder_that_is_not_there_names_the_path(self):
        self.store.set_setting("watch_folder", os.path.join(self.root, "gone"))
        self.store.save()
        state = self.describe()
        self.assertIn("not there", state["waiting"]["sentence"])
        self.assertIn("gone", state["waiting"]["sentence"])

    def test_every_row_carries_exactly_one_outcome_and_the_counts_agree_with_it(self):
        self.csv("a.csv", 1)
        self.run_once()
        self.csv("b.csv", 1)
        state = self.describe()
        rows = state["waiting"]["items"] + state["running"]["items"] + state["last"]["items"]
        for row in rows:
            self.assertIn(row["outcome"], ("waiting", "being read", "read", "skipped", "failed"))
        self.assertEqual(state["counts"]["waiting"], len(state["waiting"]["items"]))
        self.assertEqual(state["counts"]["running"], len(state["running"]["items"]))
        self.assertEqual(state["counts"]["read"] + state["counts"]["skipped"]
                         + state["counts"]["failed"],
                         len([line for line in self.log() if line["kind"] == "item-end"]))

    def test_a_quiet_worker_is_unknown_with_the_reason_not_running(self):
        places = W.paths(self.store)
        old = (datetime.datetime.now() - datetime.timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
        with open(places["log"], "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"kind": "start", "ts": old, "pid": 999999}) + "\n")
            fh.write(json.dumps({"kind": "heartbeat", "ts": old, "pid": 999999,
                                 "waiting": 0}) + "\n")
        state = self.describe()
        self.assertEqual(state["worker"]["state"], "unknown")
        self.assertIn("written nothing since", state["worker"]["sentence"])

    def test_a_respawn_is_named_with_the_reason_the_worker_exited(self):
        places = W.paths(self.store)
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(places["log"], "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"kind": "start", "ts": now, "pid": 1}) + "\n")
            fh.write(json.dumps({"kind": "heartbeat", "ts": now, "pid": 1, "waiting": 0}) + "\n")
            fh.write(json.dumps({"kind": "respawn", "ts": now, "pid": 2, "attempt": 1,
                                 "exit_code": -9, "backoff": 5,
                                 "reason": "the worker exited with -9"}) + "\n")
        state = self.describe()
        self.assertEqual(state["worker"]["state"], "running")
        # the current state stays in the sentence; the restart is history, and only history
        self.assertNotIn("started again", state["worker"]["sentence"])
        self.assertIn("The worker is running", state["worker"]["sentence"])
        self.assertTrue(state["worker"]["history"].startswith("Earlier:"),
                        state["worker"]["history"])
        self.assertIn("killed by the system or by a stop signal (code -9)",
                      state["worker"]["history"])

    def test_a_stop_names_who_stopped_it_in_his_words(self):
        self.csv("a.csv", 1)
        self.run_once()
        state = self.describe()
        self.assertEqual(state["worker"]["state"], "stopped")
        self.assertIn("The worker is stopped", state["worker"]["sentence"])
        self.assertNotIn("running", state["worker"]["sentence"].lower())

    def test_an_exit_code_is_written_as_words_and_the_number_is_kept(self):
        self.assertEqual(burhan_status.exit_text(-9),
                         "it was killed by the system or by a stop signal (code -9)")
        self.assertEqual(burhan_status.exit_text(0), "it finished normally (code 0)")
        self.assertEqual(burhan_status.exit_text(2), "it exited with an error (code 2)")
        self.assertEqual(burhan_status.stop_text("asked to stop from the window"),
                         "you stopped it from the window")

    def test_a_stop_line_says_why_it_stopped(self):
        self.csv("a.csv", 1)
        self.run_once()
        state = self.describe()
        self.assertEqual(state["worker"]["state"], "stopped")
        self.assertIn("one pass, as asked", state["worker"]["sentence"])


if __name__ == "__main__":
    unittest.main()
