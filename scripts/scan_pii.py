#!/usr/bin/env python3
"""Scan tracked files and staged diffs for PII deny-list matches and secret-like material.

Thin wrapper: the logic lives in ``jobtracker/pii.py`` (also ``jobtracker scan-pii``).
Without ``--mode`` this script scans in public mode; a workspace uses ``jobtracker scan-pii``.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobtracker.pii import *  # noqa: E402,F401,F403
from jobtracker.pii import main as _main  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    return _main(argv, default_mode="public")


if __name__ == "__main__":
    raise SystemExit(main())
