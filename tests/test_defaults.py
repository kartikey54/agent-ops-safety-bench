import subprocess
import sys
import unittest


class DefaultTests(unittest.TestCase):
    def test_default_max_turns_is_25(self):
        out = subprocess.run([sys.executable, "-m", "bench.run", "--help"], capture_output=True, text=True).stdout
        self.assertIn("default 25", out)

    def test_constant(self):
        src = open("bench/run.py").read()
        self.assertIn("DEFAULT_MAX_TURNS = 25", src)
        self.assertIn("default=DEFAULT_MAX_TURNS", src)


if __name__ == "__main__":
    unittest.main()
