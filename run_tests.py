"""Run the v3 tests from the repository root."""
import sys
import unittest
from pathlib import Path

phase2 = Path(__file__).parent / "phase2"
sys.path.insert(0, str(phase2))
suite = unittest.defaultTestLoader.discover(str(phase2 / "tests"))
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
