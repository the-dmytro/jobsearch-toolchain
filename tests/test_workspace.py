"""Workspace pin, ``--root`` handling for every subcommand, and payload schema agreement."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from hermetic import SCHEMAS
from hermetic import set_up_module as setUpModule  # noqa: F401
from hermetic import tear_down_module as tearDownModule  # noqa: F401
from jsonschema import Draft202012Validator

from jobtracker import __version__
from jobtracker import cli as jobtracker_cli
from jobtracker.automation import run_doctor, scaffold_config
from jobtracker.migrations import latest_migration_number, migration_files
from jobtracker.resources import MIGRATIONS, resource
from jobtracker.validation import validate_payload
from jobtracker.workspace import PIN_FILE, check_workspace, default_toolchain_range, satisfies

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "jobtracker" / "fixtures" / "provider_fetch"


def run_cli(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = jobtracker_cli.main(list(argv))
    return code, out.getvalue()


class TempRootCase(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)


class VersionTests(unittest.TestCase):
    def test_version_matches_the_default_pin_range(self) -> None:
        self.assertEqual(__version__.split(".")[:2], ["0", "3"])
        self.assertTrue(satisfies(__version__, default_toolchain_range()))
        self.assertEqual(default_toolchain_range("0.3.7"), ">=0.3,<0.4")

    def test_specifier_ranges(self) -> None:
        self.assertTrue(satisfies("0.3.0", ">=0.3,<0.4"))
        self.assertTrue(satisfies("0.3.9rc1", ">=0.3,<0.4"))
        self.assertFalse(satisfies("0.4.0", ">=0.3,<0.4"))
        self.assertFalse(satisfies("0.2.9", ">=0.3,<0.4"))
        self.assertTrue(satisfies("1.0", "==1.0.0"))
        self.assertTrue(satisfies("1.0.1", "!=1.0.0"))
        for bad in ("", "~=0.3", ">=abc"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                satisfies("0.3.0", bad)


class PackagedMigrationTests(unittest.TestCase):
    def test_migrations_load_from_the_package_in_order(self) -> None:
        names = [entry.name for entry in migration_files()]

        self.assertEqual(names, sorted(names))
        self.assertEqual(names[0], "001_initial_schema.sql")
        self.assertEqual(latest_migration_number(), names[-1].split("_", 1)[0])
        self.assertTrue(resource(MIGRATIONS, names[-1]).read_text(encoding="utf-8").strip())


class CheckWorkspaceTests(TempRootCase):
    def write_pin(self, text: str) -> None:
        (self.root / PIN_FILE).write_text(text, encoding="utf-8")

    def test_missing_pin_is_a_warning_suggesting_init(self) -> None:
        result = check_workspace(self.root)

        self.assertEqual((result["errors"], result["issues"]), ([], []))
        self.assertIn("jobtracker init", result["warnings"][0])

    def test_matching_pin_is_clean(self) -> None:
        self.write_pin(f'toolchain = ">=0.3,<0.4"\nschema = "{latest_migration_number()}"\n')

        result = check_workspace(self.root)

        self.assertEqual((result["errors"], result["issues"], result["warnings"]), ([], [], []))

    def test_toolchain_outside_the_range_is_an_error(self) -> None:
        self.write_pin('toolchain = ">=0.4,<0.5"\nschema = "008"\n')

        result = check_workspace(self.root)

        self.assertIn("does not satisfy", result["errors"][0])

    def test_older_schema_is_an_action_item_suggesting_migrate(self) -> None:
        self.write_pin('toolchain = ">=0.3,<0.4"\nschema = "006"\n')

        result = check_workspace(self.root)

        self.assertEqual(result["errors"], [])
        self.assertIn("jobtracker migrate", result["issues"][0])

    def test_unreadable_or_invalid_pin_is_an_error(self) -> None:
        self.write_pin("toolchain = [\n")
        self.assertIn("not readable", check_workspace(self.root)["errors"][0])
        self.write_pin('toolchain = "~=0.3"\n')
        self.assertTrue(check_workspace(self.root)["errors"])
        self.write_pin('schema = "soon"\n')
        self.assertTrue(check_workspace(self.root)["errors"])


class DoctorWorkspaceTests(TempRootCase):
    def fill_profile(self) -> None:
        for name in ("cv.md", "preferences.md", "project_evidence.md", "writing_style.md"):
            (self.root / "profile" / name).write_text("Filled.\n", encoding="utf-8")

    def test_init_writes_the_pin_and_doctor_is_ready(self) -> None:
        code, text = run_cli("init", "--root", str(self.root))
        self.assertEqual(code, 0)
        self.assertTrue(any(PIN_FILE in path for path in json.loads(text)["created"]))
        self.fill_profile()

        report = run_doctor(root=self.root, skip_network=True)

        self.assertEqual(report["status"], "ready", report["issues"])
        self.assertEqual(report["checks"]["workspace"]["warnings"], [])
        Draft202012Validator(json.loads((SCHEMAS / "doctor-report.v1.schema.json").read_text())).validate(
            report
        )

    def test_missing_pin_only_warns(self) -> None:
        scaffold_config(root=self.root)
        (self.root / PIN_FILE).unlink()
        self.fill_profile()

        report = run_doctor(root=self.root, skip_network=True)

        self.assertEqual(report["status"], "ready")
        self.assertIn("jobtracker init", report["checks"]["workspace"]["warnings"][0])

    def test_older_schema_is_an_action_required(self) -> None:
        scaffold_config(root=self.root)
        (self.root / PIN_FILE).write_text('toolchain = ">=0.3,<0.4"\nschema = "007"\n', encoding="utf-8")
        self.fill_profile()

        report = run_doctor(root=self.root, skip_network=True)

        self.assertEqual(report["status"], "action_required")
        self.assertTrue(any("jobtracker migrate" in issue for issue in report["issues"]))

    def test_incompatible_toolchain_is_an_error_even_without_config(self) -> None:
        (self.root / PIN_FILE).write_text('toolchain = ">=9.0"\n', encoding="utf-8")

        report = run_doctor(root=self.root, skip_network=True)

        self.assertEqual(report["status"], "error")
        self.assertFalse(report["ok"])

    def test_init_never_overwrites_an_existing_pin_even_with_force(self) -> None:
        pin = self.root / PIN_FILE
        pin.write_text('toolchain = ">=0.3,<0.4"\nschema = "003"\n', encoding="utf-8")

        code, _ = run_cli("init", "--root", str(self.root), "--force")

        self.assertEqual(code, 0)
        self.assertIn('schema = "003"', pin.read_text(encoding="utf-8"))


class RootOptionTests(TempRootCase):
    def test_every_subcommand_accepts_root_defaulting_to_the_current_directory(self) -> None:
        missing: list[str] = []

        def walk(parser: argparse.ArgumentParser, prefix: str) -> None:
            nested = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
            if nested:
                for name, child in nested[0].choices.items():
                    walk(child, f"{prefix} {name}".strip())
                return
            roots = [a for a in parser._actions if "--root" in a.option_strings]
            if not roots or roots[0].default != ".":
                missing.append(prefix)

        walk(jobtracker_cli.build_parser(), "")

        self.assertEqual(missing, [])

    def test_validate_payload_resolves_paths_from_root(self) -> None:
        payload = {
            "run": {"run_key": "r-1", "status": "completed"},
            "opportunities": [{"title": "Engineer", "external_id": "x-1"}],
        }
        (self.root / "in").mkdir()
        (self.root / "in/p.json").write_text(json.dumps(payload), encoding="utf-8")

        code, text = run_cli(
            "validate-payload",
            "--provider",
            "example",
            "--payload",
            "in/p.json",
            "--normalized-out",
            "out/n.json",
            "--root",
            str(self.root),
        )

        self.assertEqual(code, 0)
        self.assertTrue(json.loads(text)["ok"])
        self.assertTrue((self.root / "out/n.json").is_file())
        self.assertFalse(Path("out/n.json").exists())

    def test_build_local_index_default_payload_dir_is_under_root(self) -> None:
        directory = self.root / "outputs/automation-payloads"
        directory.mkdir(parents=True)
        payload = {
            "run": {"run_key": "r-1", "status": "completed"},
            "opportunities": [{"title": "Engineer", "external_id": "x-1", "company": "Example"}],
        }
        (directory / "example.payload.json").write_text(json.dumps(payload), encoding="utf-8")

        _, with_root = run_cli("build-local-index", "--root", str(self.root))
        _, without = run_cli("build-local-index")

        self.assertGreater(json.loads(with_root)["entries"], 0)
        self.assertEqual(json.loads(without)["entries"], 0)

    def test_parse_upwork_alerts_resolves_paths_from_root(self) -> None:
        (self.root / "source.json").write_text(
            json.dumps({"run": {"run_key": "u-1", "status": "completed"}, "source_items": []}),
            encoding="utf-8",
        )

        code, _ = run_cli(
            "parse-upwork-alerts",
            "--source-payload",
            "source.json",
            "--output",
            "parsed/upwork.json",
            "--root",
            str(self.root),
        )

        self.assertEqual(code, 0)
        self.assertTrue((self.root / "parsed/upwork.json").is_file())

    def test_fetch_greenhouse_jobs_dry_run_writes_payload_under_root(self) -> None:
        code, _ = run_cli(
            "fetch-greenhouse-jobs",
            "--dry-run",
            "--root",
            str(self.root),
            "--fixture-dir",
            str(FIXTURE_DIR),
            "--payload-out",
            "out/greenhouse.json",
            "--now",
            "2026-04-29T09:00:00+00:00",
        )

        self.assertEqual(code, 0)
        self.assertTrue((self.root / "out/greenhouse.json").is_file())

    def test_fetch_greenhouse_jobs_uses_the_root_profile_targets(self) -> None:
        (self.root / "profile").mkdir()
        (self.root / "profile/provider_targets.toml").write_text("[providers.greenhouse]\n", encoding="utf-8")

        _, text = run_cli(
            "fetch-greenhouse-jobs",
            "--dry-run",
            "--root",
            str(self.root),
            "--fixture-dir",
            str(FIXTURE_DIR),
            "--now",
            "2026-04-29T09:00:00+00:00",
        )

        self.assertIn("board tokens", " ".join(json.loads(text)["blockers"]))

    def test_benchmark_sources_runs_against_packaged_fixtures_from_any_root(self) -> None:
        code, text = run_cli("benchmark-sources", "--providers", "dou", "--root", str(self.root))

        self.assertEqual(code, 0)
        self.assertEqual(json.loads(text)["results"][0]["status"], "completed")

    def test_doctor_and_run_default_root_is_the_current_directory(self) -> None:
        scaffold_config(root=self.root)
        previous = Path.cwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(self.root)

        code, text = run_cli("doctor", "--skip-network")

        self.assertEqual(code, 1)  # unfilled profile placeholders, found through the default root
        self.assertIn("profile", text)


class PayloadSchemaAgreementTests(unittest.TestCase):
    """The Python validator is what runs; the shipped JSON Schema is the published contract.

    ``jsonschema`` is a development dependency only, so the schema is not evaluated at
    runtime. This test keeps the two in step: payloads the validator rejects violate the
    schema, and what it accepts normalizes into a schema-valid document.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = Draft202012Validator(
            json.loads((SCHEMAS / "automation-payload.v1.schema.json").read_text(encoding="utf-8"))
        )

    ACCEPTED = {
        "canonical": {
            "run": {"run_key": "r-1", "status": "completed"},
            "source_items": [{"source_type": "email", "external_id": "m-1"}],
            "opportunities": [{"title": "Engineer", "external_id": "x-1", "source_items": ["m-1"]}],
        },
        "url_only_identity": {
            "run": {"run_key": "r-2", "status": "partial"},
            "opportunities": [{"title": "Engineer", "source_url": "https://jobs.example.invalid/x-2"}],
        },
        "legacy_aliases": {
            "run": {"run_key": "r-3", "status": "failed"},
            "emails": [{"message_id": "m-3"}],
            "jobs": [{"job_title": "Engineer", "url": "https://jobs.example.invalid/x-3"}],
        },
        "empty": {"run": {"run_key": "r-4", "status": "completed"}},
    }
    REJECTED = {
        "run_not_object": {"run": "x", "opportunities": []},
        "missing_run": {"opportunities": []},
        "missing_title": {
            "run": {"run_key": "r", "status": "completed"},
            "opportunities": [{"external_id": "1"}],
        },
        "missing_identity": {
            "run": {"run_key": "r", "status": "completed"},
            "opportunities": [{"title": "T"}],
        },
        "opportunities_not_list": {"run": {"run_key": "r", "status": "completed"}, "opportunities": {}},
        "source_items_not_list": {"run": {"run_key": "r", "status": "completed"}, "source_items": {}},
    }

    def test_accepted_payloads_normalize_into_schema_valid_documents(self) -> None:
        for name, payload in self.ACCEPTED.items():
            with self.subTest(name):
                result = validate_payload(payload, provider="example")
                self.assertTrue(result.ok, result.errors)
                self.assertEqual([e.message for e in self.validator.iter_errors(result.normalized)], [])

    def test_rejected_payloads_violate_the_schema_too(self) -> None:
        for name, payload in self.REJECTED.items():
            with self.subTest(name):
                self.assertFalse(validate_payload(payload, provider="example").ok)
                self.assertTrue(list(self.validator.iter_errors(payload)))


if __name__ == "__main__":
    unittest.main()
