"""Agent-plugin distribution: manifests, install hooks, Vibe installer, workspace template, scan-pii."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hermetic import set_up_module as setUpModule  # noqa: F401
from hermetic import tear_down_module as tearDownModule  # noqa: F401

from jobtracker import __version__, pii
from jobtracker import cli as jobtracker_cli
from jobtracker.workspace import PIN_FILE

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "scripts/install-vibe-plugin"
CLAUDE_HOOK = ROOT / "scripts/claude-plugin-session-start"
VIBE_HOOK = ROOT / "scripts/vibe-plugin-session-start"
PYPROJECT_VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
# Built at runtime so this file does not trip the repository's own secret scan.
FAKE_TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
FAKE_EMAIL = "someone" + "@" + "personal-mail.dev"


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        check=True,
        capture_output=True,
    )


def _executable(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def _fake_runtime(data: Path, version: str) -> Path:
    """A runtime directory that looks installed: a `jobtracker` binary and a python reporting `version`."""
    _executable(data / "runtime/bin/python", f"#!/bin/sh\necho {version}\n")
    return _executable(data / "runtime/bin/jobtracker", "#!/bin/sh\nexit 0\n")


class ManifestTests(unittest.TestCase):
    def test_versions_agree_with_pyproject(self) -> None:
        for path in (".claude-plugin/plugin.json", ".cursor-plugin/plugin.json", "plugin.json"):
            with self.subTest(path=path):
                self.assertEqual(_load(path)["version"], PYPROJECT_VERSION)
        self.assertEqual(__version__, PYPROJECT_VERSION)

    def test_plugin_and_marketplace_names_agree(self) -> None:
        for path in (".claude-plugin/plugin.json", ".cursor-plugin/plugin.json", "plugin.json"):
            self.assertEqual(_load(path)["name"], "jobsearch", path)
        claude = _load(".claude-plugin/marketplace.json")
        codex = _load(".agents/plugins/marketplace.json")
        self.assertEqual(claude["name"], "jobsearch-toolchain")
        self.assertEqual(codex["name"], "jobsearch-toolchain")
        self.assertEqual([plugin["name"] for plugin in claude["plugins"]], ["jobsearch"])
        self.assertEqual([plugin["name"] for plugin in codex["plugins"]], ["jobsearch"])
        self.assertEqual(claude["plugins"][0]["source"], "./")
        self.assertEqual(codex["plugins"][0]["source"]["path"], "./")

    def test_grok_build_manifest_points_at_skills_and_agents(self) -> None:
        manifest = _load(".cursor-plugin/plugin.json")
        self.assertEqual(manifest["skills"], "./skills/")
        self.assertEqual(manifest["agents"], "./agents/")
        self.assertEqual(manifest["displayName"], "JobSearch")

    def test_hooks_reference_existing_scripts(self) -> None:
        command = _load(".claude-plugin/plugin.json")["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        self.assertIn("scripts/claude-plugin-session-start", command)
        hooks = tomllib.loads((ROOT / "ai.mistral.vibe/hooks.toml").read_text(encoding="utf-8"))
        self.assertIn("scripts/vibe-plugin-session-start", hooks["hooks"][0]["command"])
        for script in (CLAUDE_HOOK, VIBE_HOOK, INSTALLER):
            self.assertTrue(os.access(script, os.X_OK), script)


class SessionStartHookTests(unittest.TestCase):
    def _run(self, hook: Path, env_overrides: dict[str, str], stdin: str = "{}"):
        env = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp")}
        env.update(env_overrides)
        return subprocess.run(["/bin/sh", str(hook)], input=stdin, capture_output=True, text=True, env=env)

    def test_skip_when_cli_is_on_path(self) -> None:
        for hook, root_var in ((CLAUDE_HOOK, "CLAUDE_PLUGIN_ROOT"), (VIBE_HOOK, "PLUGIN_ROOT")):
            with self.subTest(hook=hook.name), tempfile.TemporaryDirectory() as directory:
                bin_dir = Path(directory)
                _executable(bin_dir / "jobtracker", "#!/bin/sh\nexit 0\n")
                result = self._run(hook, {"PATH": f"{bin_dir}:/usr/bin:/bin", root_var: str(ROOT)})
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_no_op_without_plugin_root(self) -> None:
        for hook, root_var, data_var in (
            (CLAUDE_HOOK, "CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA"),
            (VIBE_HOOK, "PLUGIN_ROOT", "PLUGIN_DATA"),
        ):
            with self.subTest(hook=hook.name), tempfile.TemporaryDirectory() as directory:
                unset = self._run(hook, {data_var: directory})
                empty = self._run(hook, {root_var: directory, data_var: directory})
                for result in (unset, empty):
                    self.assertEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "")
                self.assertFalse((Path(directory) / "runtime").exists())

    def test_claude_exposes_existing_runtime_through_env_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            _fake_runtime(data, PYPROJECT_VERSION)
            env_file = data / "claude.env"
            result = self._run(
                CLAUDE_HOOK,
                {
                    "CLAUDE_PLUGIN_ROOT": str(ROOT),
                    "CLAUDE_PLUGIN_DATA": str(data),
                    "CLAUDE_ENV_FILE": str(env_file),
                },
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"{data}/runtime/bin", env_file.read_text(encoding="utf-8"))

    def test_vibe_reports_existing_runtime_as_additional_context(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            cli = _fake_runtime(data, PYPROJECT_VERSION)
            result = self._run(VIBE_HOOK, {"PLUGIN_ROOT": str(ROOT), "PLUGIN_DATA": str(data)})
            self.assertEqual(result.returncode, 0, result.stderr)
            context = json.loads(result.stdout)["hook_specific_output"]["additional_context"]
            self.assertIn(str(cli), context)

    def test_outdated_runtime_is_reinstalled_but_never_blocks(self) -> None:
        # No Python on PATH (only the shell tools the hook needs): it must report degraded mode, exit 0.
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "data"
            tools = Path(directory) / "tools"
            tools.mkdir()
            for tool in ("sed", "head", "cat", "rm", "mkdir"):
                (tools / tool).symlink_to(shutil.which(tool) or f"/bin/{tool}")
            _fake_runtime(data, "0.0.1")
            result = self._run(
                VIBE_HOOK, {"PLUGIN_ROOT": str(ROOT), "PLUGIN_DATA": str(data), "PATH": str(tools)}
            )
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertIn("degraded mode", result.stderr)


class InstallVibePluginTests(unittest.TestCase):
    def _checkout(self, root: Path) -> Path:
        repo = root / "checkout"
        (repo / "scripts").mkdir(parents=True)
        (repo / "skills/example").mkdir(parents=True)
        shutil.copy(INSTALLER, repo / "scripts/install-vibe-plugin")
        (repo / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "9.9.9"\n')
        (repo / "plugin.json").write_text(json.dumps({"name": "jobsearch"}))
        (repo / "skills/example/SKILL.md").write_text("---\nname: example\n---\n")
        _git(repo, "init", "-q")
        _git(repo, "add", ".")
        _git(repo, "commit", "-q", "-m", "fixture")
        (repo / "untracked.txt").write_text("local only\n")
        return repo

    def _install(self, repo: Path, vibe_home: Path, *args: str):
        env = os.environ.copy()
        env["VIBE_HOME"] = str(vibe_home)
        return subprocess.run(
            ["/bin/sh", str(repo / "scripts/install-vibe-plugin"), *args],
            capture_output=True,
            text=True,
            env=env,
        )

    def test_installs_committed_tree_into_user_plugins(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = self._checkout(root)
            result = self._install(repo, root / "vibe")
            self.assertEqual(result.returncode, 0, result.stderr)
            dest = root / "vibe/plugins/jobsearch"
            self.assertTrue((dest / "plugin.json").is_file())
            self.assertTrue((dest / "skills/example/SKILL.md").is_file())
            self.assertFalse((dest / "untracked.txt").exists())
            self.assertIn("9.9.9", result.stdout)
            self.assertEqual(self._install(repo, root / "vibe").returncode, 0)

    def test_installs_into_project_plugins(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = self._checkout(root)
            project = root / "project"
            project.mkdir()
            result = self._install(repo, root / "vibe", "--project", str(project))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((project / ".vibe/plugins/jobsearch/plugin.json").is_file())

    def test_refuses_to_replace_a_plugin_it_did_not_install(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = self._checkout(root)
            foreign = root / "vibe/plugins/jobsearch"
            foreign.mkdir(parents=True)
            (foreign / "keep.txt").write_text("user content\n")
            result = self._install(repo, root / "vibe")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("refusing to replace", result.stderr)
            self.assertTrue((foreign / "keep.txt").is_file())


def run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = jobtracker_cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class InitWorkspaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name) / "workspace"

    def test_creates_template_in_empty_directory(self) -> None:
        code, out, _ = run_cli("init", "--root", str(self.root), "--workspace")
        self.assertEqual(code, 0)
        for name in (
            ".gitignore",
            "AGENTS.md",
            "CLAUDE.md",
            "README.md",
            ".githooks/pre-commit",
            "customization/README.md",
            "connectors/README.md",
            "connectors/pyproject.toml",
            "connectors/jobsearch_connectors/__init__.py",
            "config/jobsearch.toml",
            PIN_FILE,
        ):
            self.assertTrue((self.root / name).is_file(), name)
        self.assertEqual((self.root / "CLAUDE.md").read_text(encoding="utf-8").strip(), "@AGENTS.md")
        self.assertTrue(os.access(self.root / ".githooks/pre-commit", os.X_OK))
        self.assertIn("scan-pii --root .", (self.root / ".githooks/pre-commit").read_text(encoding="utf-8"))
        ignore = (self.root / ".gitignore").read_text(encoding="utf-8")
        for pattern in (".env", "outputs/", "*.sqlite*", ".venv/", ".jobsearch-cache/"):
            self.assertIn(pattern, ignore.splitlines())
        agents = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        for skill in (
            "jobsearch-setup",
            "jobsearch-environment",
            "jobsearch-run",
            "jobsearch-mail",
            "jobsearch-crm-analytics",
        ):
            self.assertIn(skill, agents)
        self.assertIn("core.hooksPath .githooks", json.loads(out)["next_step_workspace"])

    def test_never_overwrites_existing_files(self) -> None:
        self.root.mkdir()
        (self.root / "AGENTS.md").write_text("mine\n", encoding="utf-8")
        code, out, _ = run_cli("init", "--root", str(self.root), "--workspace", "--force")
        self.assertEqual(code, 0)
        self.assertEqual((self.root / "AGENTS.md").read_text(encoding="utf-8"), "mine\n")
        self.assertIn(str(self.root / "AGENTS.md"), json.loads(out)["skipped"])
        (self.root / "README.md").write_text("edited\n", encoding="utf-8")
        run_cli("init", "--root", str(self.root), "--workspace")
        self.assertEqual((self.root / "README.md").read_text(encoding="utf-8"), "edited\n")

    def test_plain_init_is_unchanged(self) -> None:
        code, _, _ = run_cli("init", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertFalse((self.root / ".githooks").exists())

    def test_generated_workspace_passes_its_own_scan(self) -> None:
        run_cli("init", "--root", str(self.root), "--workspace")
        _git(self.root, "init", "-q")
        _git(self.root, "add", "-A")
        code, out, err = run_cli("scan-pii", "--root", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertIn("PII scan passed", out)


class ScanPiiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)
        _git(self.root, "init", "-q")

    def _add(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        _git(self.root, "add", "-f", name)

    def test_mode_is_detected_from_the_pin_file(self) -> None:
        self.assertEqual(pii.detect_mode(self.root), "public")
        (self.root / PIN_FILE).write_text('toolchain = ">=0.3,<0.4"\n', encoding="utf-8")
        self.assertEqual(pii.detect_mode(self.root), "workspace")

    def test_workspace_mode_allows_personal_data_but_rejects_secrets(self) -> None:
        self._add("profile/cv.md", f"Contact: {FAKE_EMAIL}\n")
        code, _, err = run_cli("scan-pii", "--root", str(self.root), "--mode", "workspace")
        self.assertEqual(code, 0, err)
        self._add("config/notes.md", f"token {FAKE_TOKEN}\n")
        code, _, err = run_cli("scan-pii", "--root", str(self.root), "--mode", "workspace")
        self.assertEqual(code, 1)
        self.assertIn("secret-like material", err)

    def test_workspace_mode_rejects_tracked_credentials_and_databases(self) -> None:
        self._add(".env", "KEY=value\n")
        self._add("local.sqlite", "x")
        code, _, err = run_cli("scan-pii", "--root", str(self.root), "--mode", "workspace")
        self.assertEqual(code, 1)
        self.assertIn(".env: credentials file must not be tracked", err)
        self.assertIn("local.sqlite: local database must not be tracked", err)

    def test_public_mode_rejects_personal_data(self) -> None:
        self._add("notes.md", f"Contact: {FAKE_EMAIL}\n")
        code, _, err = run_cli("scan-pii", "--root", str(self.root), "--mode", "public")
        self.assertEqual(code, 1)
        self.assertIn("email address", err)

    def test_auto_mode_follows_the_pin_file(self) -> None:
        self._add("notes.md", f"Contact: {FAKE_EMAIL}\n")
        self.assertEqual(run_cli("scan-pii", "--root", str(self.root))[0], 1)
        (self.root / PIN_FILE).write_text('toolchain = ">=0.3,<0.4"\n', encoding="utf-8")
        self.assertEqual(run_cli("scan-pii", "--root", str(self.root))[0], 0)

    def test_deny_list_applies_in_workspace_mode(self) -> None:
        self._add("notes.md", "mentions Zed Example here\n")
        deny = self.root / "deny.txt"
        deny.write_text("Zed Example\n", encoding="utf-8")
        code, _, err = run_cli(
            "scan-pii", "--root", str(self.root), "--mode", "workspace", "--deny-list", str(deny)
        )
        self.assertEqual(code, 1)
        self.assertIn("deny-list pattern", err)

    def test_default_deny_list_is_ignored_in_workspace_mode(self) -> None:
        self._add("notes.md", "mentions Zed Example here\n")
        (self.root / ".pii-denylist.txt").write_text("Zed Example\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"PII_DENYLIST": "Zed Example"}):
            code, _, err = run_cli("scan-pii", "--root", str(self.root), "--mode", "workspace")
        self.assertEqual(code, 0, err)
        code, _, err = run_cli("scan-pii", "--root", str(self.root), "--mode", "public")
        self.assertEqual(code, 1)
        self.assertIn("deny-list pattern", err)

    def test_not_a_git_repository_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            code, _, err = run_cli("scan-pii", "--root", directory, "--mode", "workspace")
            self.assertEqual(code, 2)
            self.assertIn("could not read Git state", err)

    def test_script_wrapper_defaults_to_public_mode(self) -> None:
        self._add("notes.md", f"Contact: {FAKE_EMAIL}\n")
        (self.root / PIN_FILE).write_text('toolchain = ">=0.3,<0.4"\n', encoding="utf-8")
        env = {**os.environ, "PYTHONPATH": str(ROOT)}
        result = subprocess.run(
            [
                shutil.which("python3") or "python3",
                str(ROOT / "scripts/scan_pii.py"),
                "--root",
                str(self.root),
            ],
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
