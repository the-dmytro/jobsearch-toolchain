"""Supabase-backed job search tracking tools."""

from __future__ import annotations

__all__ = ["__version__"]

_FALLBACK_VERSION = "0.3.0"  # keep in step with pyproject.toml for source checkouts without metadata

try:
    from importlib.metadata import version as _metadata_version

    __version__ = _metadata_version("jobsearch-tracker")
except Exception:  # not installed (running from a bare source tree)
    __version__ = _FALLBACK_VERSION
