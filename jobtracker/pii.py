"""Scan tracked files and staged diffs for PII deny-list matches and secret-like material.

Two modes: ``public`` (the toolchain repository: deny-list, personal data and secrets) and
``workspace`` (a private data workspace, where personal names are expected: secrets,
conflict markers and runtime state that must stay untracked).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

from .workspace import PIN_FILE

DEFAULT_DENYLIST = Path(".pii-denylist.txt")
DENYLIST_ENV = "PII_DENYLIST"
MODES = ("public", "workspace")
SCAN_SKIP_PATHS = frozenset(
    {
        DEFAULT_DENYLIST,
        Path("scripts/scan_pii.py"),
        Path("jobtracker/pii.py"),
        Path("tests/test_public_safety.py"),
    }
)
ALLOWED_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "linkedin.com",
    "upwork.com",
    "greenhouse.io",
    "greenhouse-mail.io",
    "jobgether.com",
    "lever.co",
}
EMAIL_RE = re.compile(r"(?<![\w.+-])([A-Z0-9._%+-]+)@([A-Z0-9.-]+\.[A-Z]{2,})(?![\w.-])", re.IGNORECASE)
PHONE_RE = re.compile(
    r"(?<!\w)(?:(?:\+\d{1,3}[ .-]?(?:\(\d{2,4}\)|\d{2,4}))|(?:\(\d{2,4}\))|(?:\d{3}))[ .-]\d{3}[ .-]\d{4}(?!\w)"
)
HOME_PATH_RE = re.compile(r"(?:/Users/[^/\s]+|/home/[^/\s]+|[A-Za-z]:\\Users\\[^\\\s]+)")
CONFLICT_RE = re.compile(r"^(?:<{7}(?: .*)?|={7}|>{7}(?: .*)?)$", re.MULTILINE)
SECRET_RES = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\bgh[oprsu]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[A-Z0-9]{16}\b"),
    # Supabase JWT (anon or service_role): three base64url segments, first starts with eyJ.
    re.compile(r"\beyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}"),
    re.compile(r"\bsb_secret_[A-Za-z0-9_-]{20,}"),
    # OpenAI-style and Anthropic (sk-ant-) keys.
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{10,}"),
)


def _parse_patterns(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def load_patterns(path: Path, environ: Mapping[str, str] | None = None) -> list[str] | None:
    """Deny-list patterns from the file, else from PII_DENYLIST, else None (not configured).

    An empty or comment-only source counts as not configured.
    """
    if path.exists():
        patterns = _parse_patterns(path.read_text(encoding="utf-8"))
        if patterns:
            return patterns
    env = os.environ if environ is None else environ
    patterns = _parse_patterns(env.get(DENYLIST_ENV, ""))
    return patterns or None


def detect_mode(root: Path) -> str:
    """``workspace`` when the root carries the workspace pin file, else ``public``."""
    return "workspace" if (root / PIN_FILE).is_file() else "public"


def tracked_files(root: Path = Path()) -> list[Path]:
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        capture_output=True,
        check=True,
    )
    paths = [Path(p) for p in result.stdout.decode().split("\0") if p]
    return [path for path in paths if path not in SCAN_SKIP_PATHS]


def scan_tracked_path(path: Path) -> list[str]:
    """Reject files that belong to an ignored private runtime tree."""
    value = path.as_posix()
    if value == "config/jobsearch.toml":
        return [f"{value}: generated user config must not be tracked"]
    if value.startswith("profile/"):
        return [f"{value}: filled profile data must not be tracked"]
    if value.startswith(("outputs/", "Docs/Tracking/")):
        return [f"{value}: generated/private output must not be tracked"]
    if path.suffix.lower() in {".sqlite", ".sqlite3", ".db"}:
        return [f"{value}: local database must not be tracked"]
    return []


def scan_workspace_path(path: Path) -> list[str]:
    """In a private workspace profile/ and config/ are tracked; credentials and databases are not."""
    value = path.as_posix()
    if path.name == ".env" or path.name.startswith(".env."):
        if path.name != ".env.example":
            return [f"{value}: credentials file must not be tracked"]
    if value.startswith(("outputs/", ".jobsearch-cache/", ".venv/")):
        return [f"{value}: generated output or local environment must not be tracked"]
    if path.suffix.lower() in {".sqlite", ".sqlite3", ".db"}:
        return [f"{value}: local database must not be tracked"]
    return []


def staged_diff_text(root: Path = Path()) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), "diff", "--cached"],
        capture_output=True,
        check=True,
    )
    return result.stdout.decode("utf-8", errors="replace")


def staged_added_text(root: Path = Path()) -> str:
    """Return only added lines from the staged diff (ignore removals and excluded paths)."""
    excluded = {path.as_posix() for path in SCAN_SKIP_PATHS}
    current_file: str | None = None
    added: list[str] = []
    for line in staged_diff_text(root).splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
            continue
        if current_file in excluded:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:])
    return "\n".join(added)


def scan_text(text: str, patterns: list[str], label: str) -> list[str]:
    hits: list[str] = []
    for pattern in patterns:
        if pattern in text:
            hits.append(f"{label}: matched deny-list pattern: {pattern!r}")
    return hits


def scan_generic_text(text: str, label: str) -> list[str]:
    """Checks that need no personal data: conflict markers and secret-like material."""
    hits: list[str] = []
    if CONFLICT_RE.search(text):
        hits.append(f"{label}: contains a merge conflict marker")
    for secret_re in SECRET_RES:
        if secret_re.search(text):
            hits.append(f"{label}: contains secret-like material")
    return hits


def scan_structural_text(text: str, label: str) -> list[str]:
    hits = scan_generic_text(text, label)
    if HOME_PATH_RE.search(text):
        hits.append(f"{label}: contains an absolute user home path")
    for match in EMAIL_RE.finditer(text):
        domain = match.group(2).lower()
        if (
            domain not in ALLOWED_EMAIL_DOMAINS
            and not any(domain.endswith(f".{allowed}") for allowed in ALLOWED_EMAIL_DOMAINS)
            and not domain.endswith((".example", ".test", ".invalid"))
        ):
            hits.append(f"{label}: contains an email address: {match.group(0)!r}")
    if PHONE_RE.search(text):
        hits.append(f"{label}: contains a phone number")
    return hits


def scan_content(text: str, label: str, patterns: list[str] | None) -> list[str]:
    """Structural checks always run; literal deny-list matches only when patterns are configured."""
    hits = scan_structural_text(text, label)
    if patterns:
        hits = scan_text(text, patterns, label) + hits
    return hits


def scan_workspace_content(text: str, label: str, patterns: list[str] | None) -> list[str]:
    """Workspace mode: secrets and conflict markers; deny-list only when passed explicitly."""
    hits = scan_generic_text(text, label)
    if patterns:
        hits = scan_text(text, patterns, label) + hits
    return hits


def scan_file(path: Path, patterns: list[str] | None, mode: str = "public") -> list[str]:
    if not path.exists() or path.is_dir():
        return []
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    scan = scan_workspace_content if mode == "workspace" else scan_content
    return scan(content, str(path), patterns)


def main(argv: list[str] | None = None, *, default_mode: str | None = None, prog: str | None = None) -> int:
    """Run the scan. ``default_mode`` None means auto: workspace when the pin file exists."""
    parser = argparse.ArgumentParser(prog=prog, description="Scan for PII deny-list matches and secrets")
    parser.add_argument("--root", type=Path, default=Path("."), help="Repository or workspace root")
    parser.add_argument(
        "--denylist",
        "--deny-list",
        dest="denylist",
        type=Path,
        default=None,
        help="Path to deny-list file (one pattern per line); default: <root>/.pii-denylist.txt",
    )
    parser.add_argument("--mode", choices=MODES, default=default_mode, help="public or workspace")
    parser.add_argument("--staged-only", action="store_true", help="Only scan staged diff")
    args = parser.parse_args(argv)

    root: Path = args.root
    mode = args.mode or detect_mode(root)
    if mode == "workspace" and args.denylist is None:
        # A private workspace tracks its owner's own details on purpose, and its
        # .pii-denylist.txt lists exactly those details for public repositories.
        # Apply a deny-list here only when one is passed explicitly.
        patterns = None
    else:
        denylist = args.denylist if args.denylist is not None else root / DEFAULT_DENYLIST
        patterns = load_patterns(denylist)
    violations: list[str] = []
    if patterns is None and mode == "public":
        print(
            "warning: no PII deny-list configured (.pii-denylist.txt or PII_DENYLIST); "
            "skipping literal deny-list matches, structural and secret checks still run",
            file=sys.stderr,
        )
    scan_added = scan_workspace_content if mode == "workspace" else scan_content
    check_path = scan_workspace_path if mode == "workspace" else scan_tracked_path

    try:
        if not args.staged_only:
            for path in tracked_files(root):
                violations.extend(check_path(path))
                violations.extend(scan_file(root / path, patterns, mode))
        staged = staged_added_text(root)
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"PII scan could not read Git state in {root}: {exc}", file=sys.stderr)
        return 2
    violations.extend(scan_added(staged, "staged diff", patterns))

    if violations:
        print("PII scan FAILED:", file=sys.stderr)
        for v in violations:
            print(f"  - {v}", file=sys.stderr)
        return 1

    print("PII scan passed.")
    return 0
