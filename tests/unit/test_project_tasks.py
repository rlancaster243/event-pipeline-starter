from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).parents[2]
TASK_SCRIPT = ROOT / "scripts" / "project_tasks.py"


def _load_tasks_module() -> ModuleType:
    assert TASK_SCRIPT.is_file(), "project task orchestrator is missing"
    spec = importlib.util.spec_from_file_location("project_tasks", TASK_SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RecordingRunner:
    def __init__(self, fail_on_module: str | None = None) -> None:
        self.calls: list[tuple[list[str], dict[str, Any]]] = []
        self.fail_on_module = fail_on_module

    def __call__(self, command: list[str], **kwargs: Any) -> None:
        self.calls.append((command, kwargs))
        if self.fail_on_module and self.fail_on_module in command:
            raise subprocess.CalledProcessError(42, command)


def _step_names(runner: RecordingRunner) -> list[str]:
    names: list[str] = []
    for command, _ in runner.calls:
        if "ingestion.src.generate_events" in command:
            names.append("generate")
        elif "ingestion.src.load_events" in command:
            names.append("load")
        elif "--select" in command:
            names.append("transform")
        elif "--selector" in command:
            names.append("strict-transform")
        elif "pytest" in command:
            names.append("test")
    return names


def test_pipeline_uses_injected_runner_in_fixed_order() -> None:
    module = _load_tasks_module()
    runner = RecordingRunner()
    tasks = module.ProjectTasks(root=ROOT, runner=runner)

    tasks.pipeline()

    assert _step_names(runner) == [
        "generate",
        "load",
        "transform",
        "strict-transform",
        "test",
    ]
    assert all(call[1]["check"] is True for call in runner.calls)
    assert all(call[1]["cwd"] == ROOT for call in runner.calls)


def test_pipeline_fails_fast_with_injected_runner() -> None:
    module = _load_tasks_module()
    runner = RecordingRunner(fail_on_module="ingestion.src.load_events")
    tasks = module.ProjectTasks(root=ROOT, runner=runner)

    with pytest.raises(subprocess.CalledProcessError):
        tasks.pipeline()

    assert _step_names(runner) == ["generate", "load"]


def test_dbt_commands_receive_fixed_absolute_database_environment() -> None:
    module = _load_tasks_module()
    runner = RecordingRunner()
    tasks = module.ProjectTasks(root=ROOT, runner=runner)

    tasks.transform()
    tasks.strict_transform()

    expected_database = str(ROOT / "data/event_pipeline_starter.duckdb")
    for _, kwargs in runner.calls:
        assert kwargs["env"]["DUCKDB_PATH"] == expected_database


def test_setup_installs_only_the_locked_requirements() -> None:
    module = _load_tasks_module()
    runner = RecordingRunner()
    tasks = module.ProjectTasks(root=ROOT, runner=runner)

    tasks.setup()

    assert [command for command, _ in runner.calls] == [
        ["python3.12", "-m", "venv", str(ROOT / ".venv")],
        [
            str(ROOT / ".venv/bin/python"),
            "-m",
            "pip",
            "install",
            "--requirement",
            str(ROOT / "requirements.txt"),
        ],
    ]


def test_clean_rejects_a_non_project_root(tmp_path: Path) -> None:
    module = _load_tasks_module()

    with pytest.raises(ValueError, match="Makefile"):
        module.ProjectTasks(root=tmp_path, runner=RecordingRunner())
