import gzip
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import logrot


class ParseSizeTest(unittest.TestCase):
    def test_plain_bytes(self):
        self.assertEqual(logrot.parse_size("10485760"), 10485760)

    def test_megabyte_suffix(self):
        self.assertEqual(logrot.parse_size("10M"), 10 * 1024 * 1024)

    def test_gigabyte_suffix_is_case_insensitive(self):
        self.assertEqual(logrot.parse_size("2g"), 2 * 1024 ** 3)

    def test_rejects_garbage(self):
        with self.assertRaises(logrot.RotationError):
            logrot.parse_size("ten")


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def write_log(self, name="access.log", size=64):
        path = self.root / name
        path.write_bytes(b"x" * size)
        return path


class PlanRotationTest(TempDirTest):
    def test_small_file_is_left_alone(self):
        path = self.write_log(size=8)
        self.assertIsNone(logrot.plan_rotation(path, 1024))

    def test_empty_file_is_left_alone(self):
        path = self.write_log(size=0)
        self.assertIsNone(logrot.plan_rotation(path, 1))

    def test_large_file_gets_an_archive_name(self):
        path = self.write_log(size=2048)
        plan = logrot.plan_rotation(path, 1024)
        self.assertIsNotNone(plan)
        self.assertEqual(plan.size, 2048)
        self.assertTrue(plan.archive.name.startswith("access.log."))
        self.assertTrue(plan.archive.name.endswith(".gz"))

    def test_missing_file_raises(self):
        with self.assertRaises(logrot.RotationError):
            logrot.plan_rotation(self.root / "nope.log", 10)

    def test_zero_limit_raises(self):
        path = self.write_log()
        with self.assertRaises(logrot.RotationError):
            logrot.plan_rotation(path, 0)

    def test_archive_name_avoids_collisions(self):
        path = self.write_log(size=0)
        first = logrot.next_archive_path(path, "20240101T000000")
        first.write_bytes(b"")
        second = logrot.next_archive_path(path, "20240101T000000")
        self.assertEqual(second.name, "access.log.20240101T000000-1.gz")


class CompressTest(TempDirTest):
    def test_archive_holds_the_original_bytes(self):
        path = self.write_log(size=300)
        archive = logrot.compress(logrot.plan_rotation(path, 10))
        self.assertTrue(archive.exists())
        with gzip.open(archive, "rb") as handle:
            self.assertEqual(len(handle.read()), 300)

    def test_original_is_truncated(self):
        path = self.write_log(size=300)
        logrot.compress(logrot.plan_rotation(path, 10))
        self.assertEqual(path.stat().st_size, 0)


class PruneTest(TempDirTest):
    def make_archives(self, count):
        path = self.root / "access.log"
        path.write_bytes(b"")
        for index in range(count):
            name = f"access.log.2024010{index}T000000.gz"
            (self.root / name).write_bytes(b"")
        return path

    def test_keeps_the_newest_archives(self):
        path = self.make_archives(5)
        removed = logrot.prune(path, 2)
        self.assertEqual(len(removed), 3)
        remaining = [item.name for item in logrot.list_archives(path)]
        self.assertEqual(remaining, ["access.log.20240103T000000.gz", "access.log.20240104T000000.gz"])

    def test_keep_below_one_raises(self):
        path = self.make_archives(1)
        with self.assertRaises(logrot.RotationError):
            logrot.prune(path, 0)

    def test_fewer_archives_than_keep_is_a_noop(self):
        path = self.make_archives(2)
        self.assertEqual(logrot.prune(path, 7), [])
        self.assertEqual(len(logrot.list_archives(path)), 2)
