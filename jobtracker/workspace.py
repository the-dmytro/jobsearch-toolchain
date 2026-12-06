"""The workspace pin: which toolchain and database schema a data workspace was created for.

``jobtracker init`` writes ``.jobsearch-workspace.toml`` into the workspace root and
``jobtracker doctor`` reads it, so a workspace (the folder named by ``--root``) can be
used by an installed toolchain without being a checkout of this repository.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

from . import __version__
from .migrations import latest_migration_number
from .resources import WORKSPACE_TEMPLATE, resource

PIN_FILE = ".jobsearch-workspace.toml"

_CLAUSE_RE = re.compile(r"^(>=|<=|==|!=|>|<)\s*(\d+(?:\.\d+)*)")


def parse_version(text: str) -> tuple[int, ...]:
    """Release segments of a version (``0.3.1rc1`` -> ``(0, 3, 1)``); suffixes are ignored."""
    match = re.match(r"\s*(\d+(?:\.\d+)*)", str(text))
    if not match:
        raise ValueError(f"Not a version: {text!r}")
    return tuple(int(part) for part in match.group(1).split("."))


def _pad(left: tuple[int, ...], right: tuple[int, ...]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    size = max(len(left), len(right))
    return left + (0,) * (size - len(left)), right + (0,) * (size - len(right))


def satisfies(version: str, specifier: str) -> bool:
    """True when ``version`` meets a comma-separated range such as ``>=0.3,<0.4``."""
    clauses = [clause.strip() for clause in specifier.split(",") if clause.strip()]
    if not clauses:
        raise ValueError("Empty toolchain specifier")
    for clause in clauses:
        match = _CLAUSE_RE.match(clause)
        if not match or clause[match.end() :].strip():
            raise ValueError(f"Unsupported toolchain specifier clause: {clause!r}")
        operator, wanted = match.groups()
        have, want = _pad(parse_version(version), parse_version(wanted))
        ok = {
            ">=": have >= want,
            "<=": have <= want,
            ">": have > want,
            "<": have < want,
            "==": have == want,
            "!=": have != want,
        }[operator]
        if not ok:
            return False
    return True


def default_toolchain_range(version: str = __version__) -> str:
    """The compatible range for a fresh workspace: this minor series (``>=0.3,<0.4``)."""
    release = parse_version(version)
    major, minor = release[0], release[1] if len(release) > 1 else 0
    return f">={major}.{minor},<{major}.{minor + 1}"


def render_pin() -> str:
    return (
        "# Written by `jobtracker init`; read by `jobtracker doctor`. Commit it with the workspace.\n"
        f'toolchain = "{default_toolchain_range()}"\n'
        f'schema = "{latest_migration_number()}"\n'
    )


def write_pin(root: Path) -> bool:
    """Create the pin file; never overwrite an existing one. True when a file was written."""
    path = root / PIN_FILE
    if path.exists():
        return False
    path.write_text(render_pin(), encoding="utf-8")
    return True


def _template_files(node: Any, parts: tuple[str, ...] = ()) -> list[tuple[Any, Path]]:
    """Template files with their workspace-relative targets.

    Packaged names avoid what packaging would drop or mis-detect: a ``dot_`` prefix stands for ``.``
    and a trailing ``.tmpl`` is removed (``dot_githooks/pre-commit``, ``__init__.py.tmpl``).
    """
    found: list[tuple[Any, Path]] = []
    for entry in sorted(node.iterdir(), key=lambda item: item.name):
        if entry.name == "__pycache__":
            continue
        name = entry.name.removesuffix(".tmpl")
        name = "." + name[len("dot_") :] if name.startswith("dot_") else name
        if entry.is_dir():
            found.extend(_template_files(entry, (*parts, name)))
        else:
            found.append((entry, Path(*parts, name)))
    return found


def scaffold_workspace(root: Path) -> dict[str, list[str]]:
    """Write the private-workspace template into ``root``; existing files are never overwritten."""
    created: list[str] = []
    skipped: list[str] = []
    for source, relative in _template_files(resource(WORKSPACE_TEMPLATE)):
        target = root / relative
        if target.exists():
            skipped.append(str(target))
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        if relative.parts[0] == ".githooks":
            target.chmod(0o755)
        created.append(str(target))
    return {"created": created, "skipped": skipped}


def check_workspace(root: Path, *, version: str = __version__) -> dict[str, Any]:
    """Compare the workspace pin with the running toolchain and packaged migrations.

    ``errors`` make the doctor report an error, ``issues`` are action items and
    ``warnings`` are informational.
    """
    path = root / PIN_FILE
    result: dict[str, Any] = {
        "pin_file": PIN_FILE,
        "toolchain_version": version,
        "errors": [],
        "issues": [],
        "warnings": [],
    }
    if not path.exists():
        result["warnings"].append(f"{PIN_FILE} not found in {root}; run `jobtracker init` to record the pin")
        return result
    try:
        pin = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError) as exc:
        result["errors"].append(f"{PIN_FILE} is not readable: {exc}")
        return result
    toolchain = pin.get("toolchain")
    result["toolchain"] = toolchain
    if toolchain is not None:
        try:
            if not satisfies(version, str(toolchain)):
                result["errors"].append(
                    f"toolchain {version} does not satisfy {PIN_FILE} toolchain = {toolchain!r}; "
                    "install a matching jobsearch-tracker release or update the pin after a migration"
                )
        except ValueError as exc:
            result["errors"].append(f"{PIN_FILE}: {exc}")
    schema = pin.get("schema")
    result["schema"] = schema
    latest = latest_migration_number()
    result["packaged_schema"] = latest
    if schema is not None:
        try:
            if int(str(schema)) < int(latest):
                result["issues"].append(
                    f"workspace schema {schema} is older than packaged schema {latest}; "
                    f"run `jobtracker migrate`, then set schema = {latest!r} in {PIN_FILE}"
                )
        except ValueError:
            result["errors"].append(f"{PIN_FILE}: schema must be a migration number, got {schema!r}")
    return result
