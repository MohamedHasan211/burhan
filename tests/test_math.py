"""The self-test, run as a unit test.

The checks live in burhan_selftest.py so that the installed copy can run them on
his machine with `burhan selftest`; this file makes the same checks part of the
repository's test run, one subtest each so a failure names itself.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import burhan_selftest


class MathChecks(unittest.TestCase):
    def test_every_check(self):
        for name, fn in burhan_selftest.CHECKS:
            with self.subTest(check=name):
                fn()


if __name__ == "__main__":
    unittest.main()
