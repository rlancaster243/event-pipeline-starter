from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, Sequence


Runner = Callable[..., object]

_ARTIFACT_PATHS = (
    "data/raw/events.jsonl",
    "data/event_pipeline_starter.duckdb",
    "data/event_pipeline_starter.duckdb.wal",
    "transform/dbt/target",
    "transform/dbt/logs",
    "transform/dbt/dbt_packages",
    "transform/dbt/packages",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
)
_PYTHON_CACHE_ROOTS = ("ingestion", "scripts", "tests")


class ProjectTasks:
    def __init__(
        self,
        root: Path | None = None,
        runner: Runner = subprocess.run,
    ) -> None:
        derived_root = Path(__file__).resolve().parents[1]
        self.root = (root if root is not None else derived_root).resolve()
        if not (self.root / "Makefile").is_file():
            raise ValueError(f"Project root has no Makefile: {self.root}")
        self.runner = runner
        self.venv = self.root / ".venv"
        self.database = self.root / "data/event_pipeline_starter.duckdb"
        self.raw_events = self.root / "data/raw/events.jsonl"
        self.dbt_project = self.root / "transform/dbt"

    def _run(
        self,
        command: list[str],
        *,
        environment: dict[str, str] | None = None,
    ) -> None:
        self.runner(
            command,
            cwd=self.root,
            env=environment,
            check=True,
        )

    def _venv_executable(self, name: str) -> str:
        return str(self.venv / "bin" / name)

    def setup(self) -> None:
        try:
            self._run(["python3.12", "-m", "venv", str(self.venv)])
        except subprocess.CalledProcessError:
            print(
                "error: python3.12 could not create .venv with pip.\n"
                "Install Python venv/ensurepip support and retry.\n"
                "Debian/Ubuntu: sudo apt-get install python3.12-venv",
                file=sys.stderr,
            )
            raise
        python = self._venv_executable("python")
        self._run([python, "-m", "pip", "install", "--upgrade", "pip"])
        self._run(
            [
                python,
                "-m",
                "pip",
                "install",
                "--requirement",
                str(self.root / "requirements.txt"),
            ]
        )

    def lock(self) -> None:
        pip_compile = self.venv / "bin" / "pip-compile"
        if not os.access(pip_compile, os.X_OK):
            raise RuntimeError(
                "pip-compile is unavailable; run 'make setup' first."
            )
        self._run(
            [
                str(pip_compile),
                "--strip-extras",
                "--resolver=backtracking",
                f"--output-file={self.root / 'requirements.txt'}",
                str(self.root / "requirements.in"),
            ]
        )

    def structural_validation(self) -> None:
        python = self._venv_executable("python")
        self._run(
            [python, str(self.root / "tests/unit/test_project_structure.py")]
        )
        self._run(
            [python, str(self.root / "tests/integration/test_project_layout.py")]
        )

    def typecheck(self) -> None:
        self._run(
            [
                self._venv_executable("mypy"),
                "--strict",
                str(self.root / "ingestion/src"),
                str(self.root / "ingestion/tests"),
                "--explicit-package-bases",
            ]
        )

    def dbt_debug(self) -> None:
        self._run(
            [
                self._venv_executable("dbt"),
                "debug",
                "--project-dir",
                str(self.dbt_project),
                "--profiles-dir",
                str(self.dbt_project),
            ],
            environment=self._dbt_environment(),
        )

    def generate(self) -> None:
        self._run(
            [
                self._venv_executable("python"),
                "-m",
                "ingestion.src.generate_events",
                "--output",
                str(self.raw_events),
            ]
        )

    def load(self) -> None:
        self._run(
            [
                self._venv_executable("python"),
                "-m",
                "ingestion.src.load_events",
                "--input",
                str(self.raw_events),
                "--database",
                str(self.database),
            ]
        )

    def transform(self) -> None:
        self._run(
            [
                self._venv_executable("dbt"),
                "build",
                "--select",
                "*",
                "--project-dir",
                str(self.dbt_project),
                "--profiles-dir",
                str(self.dbt_project),
            ],
            environment=self._dbt_environment(),
        )

    def strict_transform(self) -> None:
        self._run(
            [
                self._venv_executable("dbt"),
                "build",
                "--selector",
                "strict_build",
                "--warn-error",
                "--project-dir",
                str(self.dbt_project),
                "--profiles-dir",
                str(self.dbt_project),
            ],
            environment=self._dbt_environment(),
        )

    def test(self) -> None:
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(self.root)
        self._run(
            [self._venv_executable("python"), "-m", "pytest"],
            environment=environment,
        )

    def clean_artifacts(self) -> None:
        for relative_path in _ARTIFACT_PATHS:
            self._remove_allowlisted(self.root / relative_path)
        for relative_root in _PYTHON_CACHE_ROOTS:
            self._remove_python_caches(self.root / relative_root)

    def pipeline_core(self) -> None:
        self.generate()
        self.load()
        self.transform()
        self.strict_transform()

    def pipeline(self) -> None:
        self.pipeline_core()
        self.test()

    def rebuild(self) -> None:
        self.clean_artifacts()
        self.pipeline()

    def _dbt_environment(self) -> dict[str, str]:
        environment = os.environ.copy()
        environment["DUCKDB_PATH"] = str(self.database)
        return environment

    def _remove_allowlisted(self, path: Path) -> None:
        relative_path = path.relative_to(self.root)
        parent = self.root
        for part in relative_path.parts[:-1]:
            parent /= part
            if parent.is_symlink():
                raise ValueError(
                    "Refusing to delete through a symlinked project directory: "
                    f"{parent}"
                )
        if path.is_symlink():
            path.unlink()
            return
        resolved = path.resolve(strict=False)
        if resolved == self.root or self.root not in resolved.parents:
            raise ValueError(f"Refusing to delete outside project root: {resolved}")
        if resolved.is_dir():
            shutil.rmtree(resolved)
        elif resolved.exists():
            resolved.unlink()

    def _remove_python_caches(self, cache_root: Path) -> None:
        if cache_root.is_symlink() or not cache_root.is_dir():
            return
        for directory, child_directories, _ in os.walk(
            cache_root,
            topdown=True,
            followlinks=False,
        ):
            if "__pycache__" not in child_directories:
                continue
            cache = Path(directory) / "__pycache__"
            self._remove_allowlisted(cache)
            child_directories.remove("__pycache__")


_TARGET_METHODS = {
    "setup": "setup",
    "lock": "lock",
    "structural-validation": "structural_validation",
    "typecheck": "typecheck",
    "dbt-debug": "dbt_debug",
    "generate": "generate",
    "load": "load",
    "transform": "transform",
    "strict-transform": "strict_transform",
    "test": "test",
    "clean-artifacts": "clean_artifacts",
    "clean": "clean_artifacts",
    "pipeline-core": "pipeline_core",
    "pipeline": "pipeline",
    "rebuild": "rebuild",
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run fixed, project-local event pipeline tasks."
    )
    parser.add_argument("target", choices=tuple(_TARGET_METHODS))
    arguments = parser.parse_args(argv)
    tasks = ProjectTasks()
    method = getattr(tasks, _TARGET_METHODS[arguments.target])
    method()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
