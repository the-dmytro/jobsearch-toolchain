"""Build the wheel, install it into a clean virtual environment and run it in an empty workspace.

Proves the toolchain no longer needs a repository checkout: packaged migrations, schemas,
templates and provider fixtures load from the installed package and every command works
against a ``--root`` folder that holds only user data.

The build and install need PyPI (build isolation fetches setuptools, the venv fetches the
runtime dependencies). When the network is unavailable the tests skip with that reason.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from hermetic import clean_environ

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

REPO_ROOT = Path(__file__).resolve().parent.parent
NETWORK_HINTS = (
    "Could not find a version",
    "No matching distribution",
    "Connection",
    "connection",
    "Temporary failure",
    "Name or service not known",
    "nodename nor servname",
    "timed out",
    "Network is unreachable",
    "SSL",
    "Max retries",
)

EXPECTED_IN_WHEEL = (
    "jobtracker/resources/migrations/001_initial_schema.sql",
    "jobtracker/resources/migrations/008_https_sql_gateway.sql",
    "jobtracker/resources/ci_sql/plain_postgres_bootstrap.sql",
    "jobtracker/resources/seeds/demo.sql",
    "jobtracker/resources/schemas/automation-payload.v1.schema.json",
    "jobtracker/resources/schemas/doctor-report.v1.schema.json",
    "jobtracker/resources/config_templates/jobsearch.example.toml",
    "jobtracker/resources/config_templates/jobsearch.shared.example.toml",
    "jobtracker/resources/config_templates/setup-notes.example.md",
    "jobtracker/resources/profile_templates/generic/generic.toml",
    "jobtracker/resources/profile_templates/generic/calendar/event.json",
    "jobtracker/fixtures/provider_targets.toml",
    "jobtracker/fixtures/provider_fetch/greenhouse_fixture.json",
    "jobtracker/fixtures/provider_fetch/example_jsonld.html",
)


def _run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(command, text=True, capture_output=True, check=False, **kwargs)


def _looks_like_network_failure(output: str) -> bool:
    return any(hint in output for hint in NETWORK_HINTS)


def _git_status() -> str | None:
    if shutil.which("git") is None or not (REPO_ROOT / ".git").exists():
        return None
    result = _run(["git", "status", "--porcelain", "--ignored"], cwd=REPO_ROOT)
    return result.stdout if result.returncode == 0 else None


class WheelInstallTests(unittest.TestCase):
    sandbox: Path
    wheel: Path
    skip_reason: str | None = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._temp.cleanup)
        cls.sandbox = Path(cls._temp.name)
        # Build from a copy so the checkout gains no build/ or *.egg-info directories.
        source = cls.sandbox / "source"
        source.mkdir()
        shutil.copyfile(REPO_ROOT / "pyproject.toml", source / "pyproject.toml")
        shutil.copytree(
            REPO_ROOT / "jobtracker", source / "jobtracker", ignore=shutil.ignore_patterns("__pycache__")
        )
        wheelhouse = cls.sandbox / "wheelhouse"
        build = [sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "-w", str(wheelhouse)]
        build += ["--disable-pip-version-check", "--quiet"]
        result = _run(build, cwd=source)
        if result.returncode != 0 and _looks_like_network_failure(result.stdout + result.stderr):
            try:  # no network for build isolation: reuse setuptools/wheel from this interpreter
                import setuptools  # noqa: F401
                import wheel  # noqa: F401
            except ImportError:
                cls.skip_reason = "wheel build needs network access (build isolation) and it is unavailable"
                return
            result = _run([*build, "--no-build-isolation"], cwd=source)
        if result.returncode != 0:
            raise AssertionError(f"pip wheel failed:\n{result.stdout}\n{result.stderr}")
        cls.wheel = next(wheelhouse.glob("jobsearch_tracker-*.whl"))

    def setUp(self) -> None:
        if self.skip_reason:
            self.skipTest(self.skip_reason)

    def test_wheel_contains_packaged_resources_and_fixtures(self) -> None:
        with zipfile.ZipFile(self.wheel) as archive:
            names = set(archive.namelist())
        missing = [name for name in EXPECTED_IN_WHEEL if name not in names]
        self.assertEqual(missing, [])
        self.assertFalse([name for name in names if name.startswith(("db/", "schemas/", "profile/"))])

    def test_installed_wheel_runs_in_an_empty_workspace(self) -> None:
        venv = self.sandbox / "venv"
        home = self.sandbox / "home"
        tmp = self.sandbox / "tmp"
        workspace = self.sandbox / "workspace"
        for folder in (home, tmp, workspace):
            folder.mkdir()
        created = _run([sys.executable, "-m", "venv", str(venv)])
        self.assertEqual(created.returncode, 0, created.stderr)
        python = venv / "bin" / "python"
        installed = _run(
            [str(python), "-m", "pip", "install", "--disable-pip-version-check", "--quiet", str(self.wheel)]
        )
        if installed.returncode != 0:
            if _looks_like_network_failure(installed.stdout + installed.stderr):
                self.skipTest("installing runtime dependencies needs network access and it is unavailable")
            self.fail(f"pip install failed:\n{installed.stdout}\n{installed.stderr}")

        env = clean_environ()
        for name in ("PYTHONPATH", "VIRTUAL_ENV", "PYTHONHOME"):
            env.pop(name, None)
        env.update({"HOME": str(home), "TMPDIR": str(tmp), "PATH": f"{venv / 'bin'}:{env.get('PATH', '')}"})
        cli = str(venv / "bin" / "jobtracker")
        before = _git_status()

        def run_cli(*args: str) -> subprocess.CompletedProcess:
            result = _run([cli, *args], cwd=workspace, env=env)
            self.assertEqual(result.returncode, 0, f"{args}: {result.stdout}\n{result.stderr}")
            return result

        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        version = _run(
            [str(python), "-c", "import jobtracker; print(jobtracker.__version__)"], cwd=workspace, env=env
        )
        self.assertEqual(version.stdout.strip(), pyproject["project"]["version"])

        # Before `init`: once profile/provider_targets.toml exists it takes precedence over the
        # bundled fixture targets, and the neutral template names no Greenhouse boards.
        bench = json.loads(run_cli("benchmark-sources", "--providers", "greenhouse,dou").stdout)
        self.assertEqual(bench["mode"], "fixture")
        self.assertEqual([item["status"] for item in bench["results"]], ["completed", "completed"])

        init = json.loads(run_cli("init", "--root", ".").stdout)
        self.assertTrue((workspace / "config" / "jobsearch.toml").is_file())
        self.assertTrue((workspace / "profile" / "provider_targets.toml").is_file())
        self.assertTrue(any(path.endswith(".jobsearch-workspace.toml") for path in init["created"]))
        pin = tomllib.loads((workspace / ".jobsearch-workspace.toml").read_text(encoding="utf-8"))
        self.assertEqual(pin["schema"], "008")

        for name in ("cv.md", "preferences.md", "project_evidence.md", "writing_style.md"):
            (workspace / "profile" / name).write_text(f"# {name}\nFictitious content.\n", encoding="utf-8")
        report = json.loads(run_cli("doctor", "--root", ".", "--skip-network").stdout)
        self.assertEqual(report["status"], "ready", report["issues"])
        self.assertEqual(report["checks"]["workspace"]["warnings"], [])

        # Nothing leaked outside the workspace: HOME and TMPDIR stayed empty, the checkout is unchanged.
        self.assertEqual(list(home.iterdir()), [])
        self.assertEqual(list(tmp.iterdir()), [])
        self.assertEqual(
            sorted(path.name for path in self.sandbox.iterdir()),
            ["home", "source", "tmp", "venv", "wheelhouse", "workspace"],
        )
        if before is not None:
            self.assertEqual(_git_status(), before)


if __name__ == "__main__":
    unittest.main()
