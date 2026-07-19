import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import logrot


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def run_cli(self, *args):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = logrot.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_under_the_limit_prints_nothing(self):
        (self.root / "access.log").write_bytes(b"tiny")
        code, out, _ = self.run_cli("--dir", str(self.root), "--max-bytes", "1M")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "")

    def test_dry_run_skips_writing(self):
        path = self.root / "access.log"
        path.write_bytes(b"x" * 2048)
        code, out, _ = self.run_cli("--dir", str(self.root), "--max-bytes", "1024", "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(path.stat().st_size, 2048)
        self.assertIn("access.log.", out)
        self.assertEqual(list(self.root.glob("*.gz")), [])

    def test_rotation_writes_one_archive(self):
        path = self.root / "access.log"
        path.write_bytes(b"x" * 4096)
        code, out, _ = self.run_cli("--dir", str(self.root), "--max-bytes", "1K", "--keep", "2")
        self.assertEqual(code, 0)
        self.assertEqual(path.stat().st_size, 0)
        self.assertEqual(len(list(self.root.glob("*.gz"))), 1)
        self.assertTrue(out.strip().endswith(".gz"))

    def test_pattern_limits_the_scan(self):
        (self.root / "access.log").write_bytes(b"x" * 4096)
        (self.root / "notes.txt").write_bytes(b"x" * 4096)
        code, out, _ = self.run_cli("--dir", str(self.root), "--max-bytes", "1K", "--pattern", "*.txt")
        self.assertEqual(code, 0)
        self.assertIn("notes.txt.", out)
        self.assertEqual((self.root / "access.log").stat().st_size, 4096)

    def test_bad_size_exits_two(self):
        code, _, err = self.run_cli("--dir", str(self.root), "--max-bytes", "lots")
        self.assertEqual(code, 2)
        self.assertIn("not a size", err)

    def test_missing_directory_exits_two(self):
        code, _, err = self.run_cli("--dir", str(self.root / "gone"))
        self.assertEqual(code, 2)
        self.assertIn("not a directory", err)

    def test_keep_zero_exits_two(self):
        (self.root / "access.log").write_bytes(b"x" * 4096)
        code, _, err = self.run_cli("--dir", str(self.root), "--max-bytes", "1K", "--keep", "0")
        self.assertEqual(code, 2)
        self.assertIn("keep must be at least 1", err)
