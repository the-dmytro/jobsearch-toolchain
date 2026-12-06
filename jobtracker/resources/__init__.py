"""Packaged, read-only resources: SQL migrations, schemas, config and profile templates.

Everything under this package ships in the wheel and is read through
``importlib.resources``; a user's data workspace (``--root``) never has to contain a
checkout of the toolchain.
"""

from __future__ import annotations

from importlib.resources import files
from typing import Any

MIGRATIONS = "migrations"
CI_SQL = "ci_sql"
SEEDS = "seeds"
SCHEMAS = "schemas"
CONFIG_TEMPLATES = "config_templates"
PROFILE_TEMPLATES = "profile_templates"
WORKSPACE_TEMPLATE = "workspace"


def resource(*parts: str) -> Any:
    """A packaged resource path, for example ``resource("schemas", "doctor-report.v1.schema.json")``."""
    node = files(__package__)
    for part in parts:
        node = node.joinpath(part)
    return node


def read_text(*parts: str) -> str:
    return resource(*parts).read_text(encoding="utf-8")
