"""Rotate nginx access logs by size and gzip the closed files."""

from __future__ import annotations

import re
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
