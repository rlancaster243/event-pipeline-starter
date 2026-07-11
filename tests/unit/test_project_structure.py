import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[2]


class ProjectStructureTest(unittest.TestCase):
    def test_project_identity_and_learning_contract_are_present(self) -> None:
        metadata = tomllib.loads((ROOT / "project.toml").read_text(encoding="utf-8"))
        project = metadata["project"]

        self.assertEqual(project["name"], "Event Pipeline Starter")
        self.assertEqual(project["slug"], "event-pipeline-starter")
        self.assertEqual(project["platforms"], ["linux", "macos"])
        self.assertTrue((ROOT / "docs" / "problem-statement.md").is_file())
        self.assertTrue((ROOT / "docs" / "data-contracts.md").is_file())
        self.assertTrue((ROOT / "docs" / "learning-journal.md").is_file())

    def test_python_and_dependency_contract_is_declared(self) -> None:
        self.assertEqual((ROOT / ".python-version").read_text(encoding="utf-8"), "3.12\n")
        requirements_input = (ROOT / "requirements.in").read_text(encoding="utf-8")

        for dependency in (
            "duckdb",
            "dbt-duckdb",
            "pandas",
            "Faker",
            "pytest",
            "mypy",
            "pandas-stubs",
            "pip-tools",
        ):
            self.assertIn(dependency, requirements_input)
        self.assertTrue((ROOT / "requirements.txt").is_file())

    def test_ingestion_has_strict_typecheck_target(self) -> None:
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")

        self.assertIn("typecheck:", makefile)
        self.assertIn(
            '"./.venv/bin/python" "./scripts/project_tasks.py" typecheck',
            makefile,
        )


if __name__ == "__main__":
    unittest.main()
