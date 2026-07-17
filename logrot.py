"""Rotate nginx access logs by size and gzip the closed files."""

from __future__ import annotations

import argparse
import gzip
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_KEEP = 7
SIZE_RE = re.compile(r"^(?P<value>\d+)(?P<unit>[kKmMgG]?)$")
UNITS = {"": 1, "k": 1024, "m": 1024 ** 2, "g": 1024 ** 3}


class RotationError(Exception):
    """Raised when a rotation request cannot be carried out."""


@dataclass(frozen=True)
class Plan:
    """A pending rotation for a single log file."""

    path: Path
    size: int
    archive: Path


def parse_size(text: str) -> int:
    """Turn ``10485760`` or ``10M`` into a byte count."""
    match = SIZE_RE.match(text.strip())
    if match is None:
        raise RotationError(f"not a size: {text!r}")
    value = int(match.group("value"))
    unit = match.group("unit").lower()
    return value * UNITS[unit]


def list_archives(path: Path) -> list[Path]:
    """Return the archives belonging to *path*, oldest name first."""
    return sorted(path.parent.glob(f"{path.name}.*.gz"))


def next_archive_path(path: Path, stamp: str | None = None) -> Path:
    """Pick an unused archive name for *path*."""
    stamp = stamp or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    candidate = path.with_name(f"{path.name}.{stamp}.gz")
    counter = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.name}.{stamp}-{counter}.gz")
        counter += 1
    return candidate


def plan_rotation(path: Path, max_bytes: int) -> Plan | None:
    """Return a plan when *path* has reached *max_bytes*."""
    if max_bytes <= 0:
        raise RotationError("max bytes must be positive")
    if not path.is_file():
        raise RotationError(f"missing log file: {path}")
    size = path.stat().st_size
    if size == 0 or size < max_bytes:
        return None
    return Plan(path=path, size=size, archive=next_archive_path(path))


def compress(plan: Plan) -> Path:
    """Copy the live log into a gzip archive, then truncate the original."""
    with plan.path.open("rb") as source, gzip.open(plan.archive, "wb") as sink:
        shutil.copyfileobj(source, sink)
    plan.path.write_bytes(b"")
    return plan.archive


def prune(path: Path, keep: int) -> list[Path]:
    """Delete archives past *keep*, oldest first, and report them."""
    if keep < 1:
        raise RotationError("keep must be at least 1")
    archives = list_archives(path)
    stale = archives[:-keep] if len(archives) > keep else []
    for archive in stale:
        archive.unlink()
    return stale


def collect(directory: Path, pattern: str) -> list[Path]:
    """Return the regular files in *directory* matching *pattern*."""
    if not directory.is_dir():
        raise RotationError(f"not a directory: {directory}")
    return sorted(item for item in directory.glob(pattern) if item.is_file())


def rotate_file(path: Path, max_bytes: int, keep: int) -> Path | None:
    """Rotate one log file when it is big enough."""
    plan = plan_rotation(path, max_bytes)
    if plan is None:
        return None
    archive = compress(plan)
    prune(path, keep)
    return archive


def run(directory: Path, pattern: str, max_bytes: int, keep: int, dry_run: bool = False) -> list[Path]:
    """Walk the directory and rotate every matching log."""
    rotated: list[Path] = []
    for path in collect(directory, pattern):
        if dry_run:
            plan = plan_rotation(path, max_bytes)
            if plan is not None:
                rotated.append(plan.archive)
            continue
        archive = rotate_file(path, max_bytes, keep)
        if archive is not None:
            rotated.append(archive)
    return rotated


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="logrot", description="Size based nginx log rotation")
    parser.add_argument("--dir", default="/var/log/nginx", help="directory holding the logs")
    parser.add_argument("--pattern", default="*.log", help="glob for the logs to consider")
    parser.add_argument("--max-bytes", default=str(DEFAULT_MAX_BYTES), help="rotate at this size")
    parser.add_argument("--keep", type=int, default=DEFAULT_KEEP, help="archives to keep per log")
    parser.add_argument("--dry-run", action="store_true", help="print plans without touching files")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        max_bytes = parse_size(args.max_bytes)
        rotated = run(Path(args.dir), args.pattern, max_bytes, args.keep, args.dry_run)
    except RotationError as exc:
        print(f"logrot: {exc}", file=sys.stderr)
        return 2
    for archive in rotated:
        print(archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
