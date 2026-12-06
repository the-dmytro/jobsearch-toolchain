from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hermetic import set_up_module as setUpModule  # noqa: F401
from hermetic import tear_down_module as tearDownModule  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("check_docs", ROOT / "scripts/check_docs.py")
assert SPEC and SPEC.loader
check_docs = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_docs)


class DocumentationIntegrityTests(unittest.TestCase):
    def test_public_documentation_is_consistent(self) -> None:
        self.assertEqual(check_docs.collect_issues(ROOT), [])

    def collect(self, files: dict[str, str], **kwargs) -> list[str]:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            paths = []
            for name, text in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
                paths.append(path)
            with patch.object(
                check_docs, "tracked_markdown", return_value=[p for p in paths if p.suffix == ".md"]
            ):
                return check_docs.collect_issues(root, **kwargs)

    def test_vocabulary_is_scoped_to_one_folder(self) -> None:
        files = {
            "vocab.toml": 'placeholders = ["EXAMPLE_FIELD"]\n',
            "private/note.md": "{{EXAMPLE_FIELD}} {{TYPO}}\n",
            "README.md": "{{EXAMPLE_FIELD}}\n",
        }
        issues = self.collect(files, vocabulary=Path("vocab.toml"), scope="private")

        self.assertTrue(any("README.md: undocumented placeholder {{EXAMPLE_FIELD}}" in i for i in issues))
        self.assertTrue(any("note.md: undocumented placeholder {{TYPO}}" in i for i in issues))
        self.assertFalse(any("note.md: undocumented placeholder {{EXAMPLE_FIELD}}" in i for i in issues))

    def test_no_vocabulary_file_is_a_no_op(self) -> None:
        files = {"profile/note.md": "{{EXAMPLE_FIELD}}\n"}
        for kwargs in ({}, {"vocabulary": Path("missing.toml")}):
            with self.subTest(kwargs=kwargs):
                issues = self.collect(files, **kwargs)
                self.assertEqual(len(issues), 1)
                self.assertIn("undocumented placeholder {{EXAMPLE_FIELD}}", issues[0])

    def test_vocabulary_path_and_scope_come_from_the_environment(self) -> None:
        files = {"vocab.toml": 'placeholders = ["EXAMPLE_FIELD"]\n', "profile/note.md": "{{EXAMPLE_FIELD}}\n"}
        with patch.dict("os.environ", {check_docs.VOCABULARY_ENV: "vocab.toml"}):
            self.assertEqual(self.collect(files), [])

    def test_invalid_vocabulary_is_reported(self) -> None:
        for text in ('placeholders = ["lower"]\n', 'placeholders = "x"\n', "not toml ["):
            with self.subTest(text=text):
                issues = self.collect({"vocab.toml": text}, vocabulary=Path("vocab.toml"))
                self.assertEqual(len(issues), 1)
                self.assertIn("vocab.toml", issues[0])

    def test_example_vocabulary_ships_and_loads(self) -> None:
        loaded = check_docs.load_vocabulary(ROOT / "examples/check-docs-vocabulary.example.toml")

        self.assertIsInstance(loaded, set)
        self.assertTrue(loaded)

    def test_broken_links_and_unsupported_commands_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "README.md"
            path.write_text(
                "[missing](nope.md)\n```bash\npython -m jobtracker fetch-myboard\n```\n",
                encoding="utf-8",
            )

            issues = check_docs.check_document(path, root=root, allowed_placeholders=set())

        self.assertTrue(any("broken local link" in issue for issue in issues))
        self.assertTrue(any("nonexistent provider-specific" in issue for issue in issues))


if __name__ == "__main__":
    unittest.main()
