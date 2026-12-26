"""Regression tests for the entirely local, deterministic race-condition lab."""
import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab"))
import race_lab  # noqa: E402


class RaceLabTests(unittest.TestCase):
    def run_and_capture(self, mode):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            value = race_lab.run(mode)
        return value, output.getvalue()

    def test_vulnerable_state_exceeds_limit(self):
        quantity, output = self.run_and_capture("vulnerable")
        self.assertEqual(quantity, 110)
        self.assertGreater(quantity, race_lab.LIMIT)
        self.assertIn("invariant=VIOLATED", output)
        self.assertEqual(output.count("200 accepted"), 2)

    def test_atomic_update_enforces_limit(self):
        quantity, output = self.run_and_capture("safe")
        self.assertEqual(quantity, 100)
        self.assertLessEqual(quantity, race_lab.LIMIT)
        self.assertIn("invariant=RESPECTED", output)
        self.assertEqual(output.count("200 accepted"), 1)
        self.assertEqual(output.count("409 denied"), 1)


if __name__ == "__main__":
    unittest.main()
