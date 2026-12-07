import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import logrot


class CollectTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_pattern_limits_the_matches(self):
        (self.root / "access.log").write_bytes(b"a")
        (self.root / "error.log").write_bytes(b"b")
        (self.root / "access.log.1").write_bytes(b"c")
        found = logrot.collect(self.root, "access*.log")
        self.assertEqual([item.name for item in found], ["access.log"])

    def test_directories_are_skipped(self):
        (self.root / "access.log").mkdir()
        self.assertEqual(logrot.collect(self.root, "*.log"), [])

    def test_missing_directory_raises(self):
        with self.assertRaises(logrot.RotationError):
            logrot.collect(self.root / "gone", "*.log")
