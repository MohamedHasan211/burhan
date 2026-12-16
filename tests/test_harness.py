"""The harness: how a window is started, and the two ways it held a Windows job hostage.

Both faults were in the test harness, not in the tool, and neither shows up in a Linux
run: a launcher called as `& cmd /c "Burhan.cmd"` does not come back while the window it
opened is running, so the step sat there until the job's timeout; and a launch that says
"the file is being used by another process" does not say which process. These tests read
the files that carry those rules.
"""
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)


def read(name, mode="r"):
    path = os.path.join(TOOL, name)
    if "b" in mode:
        with open(path, mode) as fh:
            return fh.read()
    with open(path, mode, encoding="utf-8") as fh:
        return fh.read()


class TheWindowIsStartedWithoutWaitingForIt(unittest.TestCase):
    def test_the_launcher_is_started_and_waited_on_with_its_own_timeout(self):
        script = read("tests/start-window.ps1")
        self.assertIn("Start-Process", script)
        self.assertIn("WaitForExit($LaunchSeconds * 1000)", script)
        # the call that never comes back: it waits for the window the launcher opened
        self.assertNotIn("& $cmd", script)
        # a launcher that falls into its "python is not installed" path ends with pause,
        # which would wait for a keypress that never comes
        self.assertIn("-RedirectStandardInput", script)

    def test_a_launch_that_says_a_file_is_in_use_says_who_holds_it(self):
        script = read("tests/start-window.ps1")
        self.assertIn("being used by another process", script)
        self.assertIn("function Show-FileHolders", script)
        # the process list, the window processes, and a real open with no sharing at all
        self.assertIn("Get-CimInstance Win32_Process", script)
        self.assertIn("[System.IO.FileShare]::None", script)
        # and a launch that does not return fails as a launch instead of holding the job
        self.assertIn("A launch that does not return is a failed launch", script)

    def test_the_workflow_never_calls_a_launcher_directly(self):
        workflow = read(".github/workflows/tests.yml")
        self.assertNotIn("& $cmd", workflow)
        # every window in the workflow goes through the one harness
        self.assertGreaterEqual(workflow.count("tests/start-window.ps1"), 8)
        # and no step reads the url out of the log by hand any more
        self.assertNotIn('Split("`n")[0]', workflow)


class TheLauncherLogIsNotHeldByTheWindow(unittest.TestCase):
    def test_pythonw_output_does_not_go_into_the_launchers_own_log(self):
        launcher = read("Burhan.cmd")
        self.assertIn('1>>"%BURHAN_START_LOG%.pythonw"', launcher)
        self.assertNotIn('pythonw "%~dp0burhan_ui.py" 1>>"%BURHAN_START_LOG%" 2>&1', launcher)
        # the launcher still records that it started the window, in its own log
        self.assertIn('pythonw started>>"%BURHAN_START_LOG%"', launcher)

    def test_the_launcher_keeps_its_windows_line_endings(self):
        raw = read("Burhan.cmd", "rb")
        self.assertIn(b"\r\n", raw)
        self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"),
                         "a bare LF in a .cmd file is misread by cmd.exe")


class ThePanelPrintsWhatItShows(unittest.TestCase):
    def test_the_panel_script_reads_the_earlier_sentence_it_renders(self):
        script = read("tests/worker-panel.mjs")
        self.assertIn('"respawn"', script)
        self.assertIn("Earlier:", script)
        # the sentence the panel renders, not only the log line beside it
        self.assertIn('say("  earlier: " + earlier)', script)

    def test_the_worker_job_reads_that_sentence_on_windows(self):
        workflow = read(".github/workflows/tests.yml")
        self.assertIn("worker-panel.mjs respawn", workflow)
        self.assertIn('if ($shown -notmatch "Earlier: ")', workflow)


if __name__ == "__main__":
    unittest.main()
