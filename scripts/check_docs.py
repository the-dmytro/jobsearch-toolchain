#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
PLACEHOLDER_RE = re.compile(r"\{\{[A-Z0-9_]+\}\}")
UNSUPPORTED = {
    "fetch-myboard": "nonexistent provider-specific command",
    "register_parser": "nonexistent mail registration API",
    'kind = "eml"': "EML is not an inbox connector kind",
    "def upsert_run(": "obsolete JobStore signature",
    "[[pipelines]]": "obsolete pipeline array syntax",
    "[identity]": "unsupported config section",
    "Supabase-backed": "obsolete product description",
}
VOCABULARY_ENV = "CHECK_DOCS_VOCABULARY"
VOCABULARY_SCOPE_ENV = "CHECK_DOCS_VOCABULARY_SCOPE"
DEFAULT_VOCABULARY_SCOPE = "profile"
JOBTRACKER_COMMANDS = {
    "benchmark-sources",
    "build-local-index",
    "calendar",
    "check-duplicates",
    "compact-db",
    "db-smoke",
    "dedupe-candidates",
    "doctor",
    "scan-pii",
    "discover-mail-folders",
    "documents",
    "export-summary",
    "fetch-mail-folder",
    "fetch-dou",
    "fetch-workua",
    "fetch-djinni",
    "fetch-greenhouse-jobs",
    "fetch-source",
    "import-greenhouse",
    "import-legacy",
    "import-linkedin-tracking",
    "init",
    "migrate",
    "parse-upwork-alerts",
    "prepare-jobboard-run",
    "probe-environment",
    "prune-local",
    "record-application",
    "run",
    "send-report-email",
    "sync-pending-runs",
    "upsert-run",
    "validate-payload",
}


def tracked_markdown(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", "*.md"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    paths = [root / value for value in result.stdout.decode().split("\0") if value]
    return [path for path in paths if path.exists()]


def _local_link_target(path: Path, raw_target: str) -> Path | None:
    target = raw_target.strip().strip("<>").split("#", 1)[0]
    if not target or target.startswith(("http://", "https://", "mailto:", "#")):
        return None
    return (path.parent / target).resolve()


def check_document(path: Path, *, root: Path, allowed_placeholders: set[str]) -> list[str]:
    text = path.read_text(encoding="utf-8")
    label = path.relative_to(root).as_posix()
    issues: list[str] = []
    for target in LINK_RE.findall(text):
        local = _local_link_target(path, target)
        if local is not None and not local.exists():
            issues.append(f"{label}: broken local link {target!r}")
    for token, reason in UNSUPPORTED.items():
        if token in text:
            issues.append(f"{label}: {reason}: {token!r}")
    for placeholder in PLACEHOLDER_RE.findall(text):
        if placeholder not in allowed_placeholders:
            issues.append(f"{label}: undocumented placeholder {placeholder}")
    for line_number, line in enumerate(text.splitlines(), 1):
        if " -m jobtracker " not in line:
            continue
        tail = line.split(" -m jobtracker ", 1)[1].strip()
        command = tail.split(maxsplit=1)[0] if tail else ""
        if command and not command.startswith(("<", "`")) and command not in JOBTRACKER_COMMANDS:
            issues.append(f"{label}:{line_number}: unsupported jobtracker command {command!r}")
    return issues


def load_vocabulary(path: Path) -> set[str] | str:
    """Placeholders from a vocabulary TOML (``placeholders = ["NAME", ...]``), or an error message."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return f"{path.name}: cannot read vocabulary: {exc}"
    names = data.get("placeholders", [])
    if not isinstance(names, list) or not all(
        isinstance(name, str) and re.fullmatch(r"[A-Z0-9_]+", name) for name in names
    ):
        return f"{path.name}: invalid placeholder name (use upper-case letters, digits and underscores)"
    return {"{{" + name + "}}" for name in names}


def collect_issues(root: Path, *, vocabulary: Path | None = None, scope: str | None = None) -> list[str]:
    """Check tracked Markdown.

    An optional private vocabulary file adds placeholders that are allowed only in
    Markdown under the ``scope`` folder (default ``profile``). Without a vocabulary
    file (the default) nothing changes. ``vocabulary`` and ``scope`` fall back to the
    ``CHECK_DOCS_VOCABULARY`` and ``CHECK_DOCS_VOCABULARY_SCOPE`` environment variables.
    """
    templates = root / "jobtracker/resources/profile_templates/generic"
    allowed = {"{{REPORT_EMAIL}}", "{{PLACEHOLDER}}"}
    for path in templates.glob("*"):
        if path.is_file():
            allowed.update(PLACEHOLDER_RE.findall(path.read_text(encoding="utf-8")))
    private_allowed = set(allowed)
    scope_name = scope or os.environ.get(VOCABULARY_SCOPE_ENV) or DEFAULT_VOCABULARY_SCOPE
    selected = vocabulary or (Path(os.environ[VOCABULARY_ENV]) if os.environ.get(VOCABULARY_ENV) else None)
    if selected is not None:
        selected = selected if selected.is_absolute() else root / selected
        if selected.is_file():
            loaded = load_vocabulary(selected)
            if isinstance(loaded, str):
                return [loaded]
            private_allowed |= loaded
    issues: list[str] = []
    for path in tracked_markdown(root):
        parts = path.relative_to(root).parts
        in_scope = bool(parts) and parts[0] == scope_name and len(parts) > 1
        issues.extend(
            check_document(path, root=root, allowed_placeholders=private_allowed if in_scope else allowed)
        )
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate tracked documentation")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--vocabulary",
        type=Path,
        help=f"optional TOML of extra placeholders for private folders (or ${VOCABULARY_ENV}); a missing file is a no-op",
    )
    parser.add_argument(
        "--vocabulary-scope",
        help=f"folder where the vocabulary applies (or ${VOCABULARY_SCOPE_ENV}; default {DEFAULT_VOCABULARY_SCOPE})",
    )
    args = parser.parse_args(argv)
    issues = collect_issues(args.root, vocabulary=args.vocabulary, scope=args.vocabulary_scope)
    if issues:
        print("Documentation check FAILED:", file=sys.stderr)
        for issue in issues:
            print(f"  - {issue}", file=sys.stderr)
        return 1
    print("Documentation check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
