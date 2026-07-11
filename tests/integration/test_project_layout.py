import unittest
from pathlib import Path

ROOT = Path(__file__).parents[2]


class ProjectLayoutTest(unittest.TestCase):
    def test_pipeline_layers_have_reviewable_entry_points(self) -> None:
        required_entry_points = (
            "ingestion/src/README.md",
            "orchestration/airflow/dags/README.md",
            "transform/dbt/dbt_project.yml",
            "quality/checks/README.md",
            "docs/runbook.md",
        )

        missing = [path for path in required_entry_points if not (ROOT / path).is_file()]
        self.assertEqual(missing, [])

    def test_dbt_uses_local_duckdb_profile(self) -> None:
        dbt_project = (ROOT / "transform/dbt/dbt_project.yml").read_text(encoding="utf-8")
        profile = (ROOT / "transform/dbt/profiles.yml").read_text(encoding="utf-8")

        self.assertIn('name: "event_pipeline_starter"', dbt_project)
        self.assertIn('profile: "event_pipeline_starter"', dbt_project)
        self.assertIn("event_pipeline_starter:", profile)
        self.assertIn("type: duckdb", profile)
        self.assertIn("env_var('DUCKDB_PATH')", profile)
        self.assertNotIn("postgres", profile.lower())

    def test_airflow_is_documentation_only_and_not_used(self) -> None:
        for relative_path in (
            "orchestration/airflow/dags/README.md",
            "orchestration/airflow/tests/README.md",
        ):
            text = (ROOT / relative_path).read_text(encoding="utf-8").lower()
            self.assertIn("airflow is not used", text)
        self.assertFalse((ROOT / "orchestration/airflow/tests/__init__.py").exists())

    def test_structural_validation_is_project_local(self) -> None:
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")

        self.assertIn(
            '"./.venv/bin/python" "./scripts/project_tasks.py" structural-validation',
            makefile,
        )
        self.assertNotIn("../../scripts", makefile)

    def test_setup_documents_actionable_venv_failure(self) -> None:
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        task_script = (ROOT / "scripts" / "project_tasks.py").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")

        self.assertIn(
            '"python3.12" "./scripts/project_tasks.py" setup',
            makefile,
        )
        self.assertIn("python3.12-venv", task_script)
        self.assertIn("python3.12-venv", readme)
        self.assertIn(". .venv/bin/activate", readme)
        self.assertIn("Linux and macOS", readme)
        self.assertNotIn("PowerShell", readme)
        self.assertNotIn("Activate.ps1", readme)

    def test_lock_target_uses_pinned_pip_tools(self) -> None:
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        lock = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        task_script = (ROOT / "scripts" / "project_tasks.py").read_text(encoding="utf-8")
        metadata = (ROOT / "project.toml").read_text(encoding="utf-8")

        self.assertIn("lock:", makefile)
        self.assertIn(
            '"./.venv/bin/python" "./scripts/project_tasks.py" lock',
            makefile,
        )
        self.assertRegex(lock, r"(?m)^pip-tools==\d")
        self.assertRegex(lock, r"(?m)^pip==\d")
        self.assertRegex(lock, r"(?m)^setuptools==\d")
        self.assertNotIn(str(ROOT), lock)
        self.assertIn('"--allow-unsafe"', task_script)
        self.assertIn('lock = "make lock"', metadata)


if __name__ == "__main__":
    unittest.main()
