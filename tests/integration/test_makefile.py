from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest


ROOT = Path(__file__).parents[2]
MAKEFILE = ROOT / "Makefile"
TASK_SCRIPT = ROOT / "scripts" / "project_tasks.py"
REQUIRED_TARGETS = (
    "setup",
    "lock",
    "structural-validation",
    "typecheck",
    "generate",
    "load",
    "transform",
    "strict-transform",
    "test",
    "clean-artifacts",
    "clean",
    "pipeline-core",
    "pipeline",
    "rebuild",
)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    project_root = tmp_path / "project with spaces"
    for directory in (
        ".venv/bin",
        "data/raw",
        "ingestion/src",
        "ingestion/tests",
        "tests",
        "transform/dbt",
        "guidance",
        "docs",
    ):
        (project_root / directory).mkdir(parents=True, exist_ok=True)
    shutil.copy2(MAKEFILE, project_root / "Makefile")
    (project_root / "scripts").mkdir()
    shutil.copy2(TASK_SCRIPT, project_root / "scripts/project_tasks.py")

    python = project_root / ".venv/bin/python"
    python.write_text(
        f"""#!/bin/sh
set -eu
case "${{1-}}:${{2-}}" in
  */scripts/project_tasks.py:*)
    exec {sys.executable!r} "$@"
    ;;
  -m:ingestion.src.generate_events)
    [ "$#" -eq 4 ]
    [ "$3" = "--output" ]
    [ "$4" = "$PWD/data/raw/events.jsonl" ]
    printf '%s\n' generate >> "$FAKE_LOG"
    : > "$4"
    ;;
  -m:ingestion.src.load_events)
    [ "$#" -eq 6 ]
    [ "$3" = "--input" ]
    [ "$4" = "$PWD/data/raw/events.jsonl" ]
    [ "$5" = "--database" ]
    [ "$6" = "$PWD/data/event_pipeline_starter.duckdb" ]
    printf '%s\n' load >> "$FAKE_LOG"
    [ "${{FAKE_LOAD_FAIL-}}" != "1" ] || exit 42
    touch "$6"
    ;;
  -m:pytest)
    [ "$#" -eq 2 ]
    [ "${{PYTHONPATH-}}" = "$PWD" ]
    printf '%s\n' test >> "$FAKE_LOG"
    ;;
  *)
    exit 64
    ;;
esac
""",
        encoding="utf-8",
    )
    python.chmod(0o755)

    dbt = project_root / ".venv/bin/dbt"
    dbt.write_text(
        """#!/bin/sh
set -eu
[ "${DUCKDB_PATH-}" = "$PWD/data/event_pipeline_starter.duckdb" ]
if [ "$#" -eq 7 ] &&
   [ "$1" = build ] && [ "$2" = --select ] && [ "$3" = "*" ] &&
   [ "$4" = --project-dir ] && [ "$5" = "$PWD/transform/dbt" ] &&
   [ "$6" = --profiles-dir ] && [ "$7" = "$PWD/transform/dbt" ]; then
  printf '%s\n' transform >> "$FAKE_LOG"
elif [ "$#" -eq 8 ] &&
     [ "$1" = build ] && [ "$2" = --selector ] &&
     [ "$3" = strict_build ] && [ "$4" = --warn-error ] &&
     [ "$5" = --project-dir ] && [ "$6" = "$PWD/transform/dbt" ] &&
     [ "$7" = --profiles-dir ] && [ "$8" = "$PWD/transform/dbt" ]; then
  printf '%s\n' strict-transform >> "$FAKE_LOG"
else
  exit 64
fi
""",
        encoding="utf-8",
    )
    dbt.chmod(0o755)
    return project_root


def _run_make(
    project: Path,
    target: str,
    *,
    environment: dict[str, str] | None = None,
    assignments: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if environment:
        env.update(environment)
    return subprocess.run(
        ["make", "-j", *assignments, target],
        cwd=project,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )


def _log_environment(project: Path, log: Path) -> dict[str, str]:
    return {"FAKE_LOG": str(log), "PATH": os.environ["PATH"]}


def test_makefile_uses_portable_make_syntax_and_required_targets() -> None:
    makefile = MAKEFILE.read_text(encoding="utf-8")

    assert TASK_SCRIPT.is_file()
    for target in REQUIRED_TARGETS:
        assert f"{target}:" in makefile
        assert target in next(
            line for line in makefile.splitlines() if line.startswith(".PHONY:")
        ).split()
    for gnu_only in (
        "$(abspath",
        "$(dir",
        "$(lastword",
        "$(MAKEFILE_LIST)",
        "--no-print-directory",
    ):
        assert gnu_only not in makefile
    assert "$(MAKE)" not in makefile
    assert "\tmake " not in makefile


def test_pipeline_executes_real_order_with_spaces_under_parallel_make(
    project: Path,
) -> None:
    log = project.parent / "pipeline.log"
    database = project / "data/event_pipeline_starter.duckdb"
    database.write_text("existing", encoding="utf-8")

    result = _run_make(
        project,
        "pipeline",
        environment=_log_environment(project, log),
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert log.read_text(encoding="utf-8").splitlines() == [
        "generate",
        "load",
        "transform",
        "strict-transform",
        "test",
    ]
    assert database.read_text(encoding="utf-8") == "existing"


def test_pipeline_fails_fast_when_load_fails(project: Path) -> None:
    log = project.parent / "failure.log"

    result = _run_make(
        project,
        "pipeline",
        environment={
            **_log_environment(project, log),
            "FAKE_LOAD_FAIL": "1",
        },
    )

    assert result.returncode != 0
    assert log.read_text(encoding="utf-8").splitlines() == ["generate", "load"]


def test_command_line_overrides_cannot_change_paths_or_inject_commands(
    project: Path,
) -> None:
    log = project.parent / "override.log"
    sentinel = project.parent / "injected"
    injection = f"touch {sentinel}; true"

    result = _run_make(
        project,
        "pipeline",
        environment=_log_environment(project, log),
        assignments=(
            f"MAKE={injection}",
            f"PROJECT_ROOT={injection}",
            f"DUCKDB_PATH={injection}",
            f"VENV={injection}",
            f"PYTHON={injection}",
        ),
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert not sentinel.exists()
    assert log.read_text(encoding="utf-8").splitlines() == [
        "generate",
        "load",
        "transform",
        "strict-transform",
        "test",
    ]


def test_clean_removes_only_allowlisted_project_artifacts(project: Path) -> None:
    outside_sentinel = project.parent / "outside-sentinel"
    outside_sentinel.write_text("keep", encoding="utf-8")
    preserved = (
        project / ".venv/bin/python",
        project / "ingestion/src/source.py",
        project / "guidance/guide.md",
        project / "docs/guide.md",
        project / "data/raw/keep.txt",
        project / "transform/dbt/.user.yml",
    )
    removed = (
        project / "data/raw/events.jsonl",
        project / "data/event_pipeline_starter.duckdb",
        project / "data/event_pipeline_starter.duckdb.wal",
        project / "transform/dbt/target/result.json",
        project / "transform/dbt/logs/dbt.log",
        project / "transform/dbt/dbt_packages/package.txt",
        project / "transform/dbt/packages/package.txt",
        project / ".pytest_cache/cache",
        project / ".mypy_cache/cache",
        project / ".ruff_cache/cache",
        project / "ingestion/src/__pycache__/source.pyc",
        project / "scripts/__pycache__/project_tasks.pyc",
        project / "tests/__pycache__/test_makefile.pyc",
    )
    for path in (*preserved[1:], *removed):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("artifact", encoding="utf-8")

    result = _run_make(
        project,
        "clean-artifacts",
        assignments=(
            f"DUCKDB_PATH=touch {project.parent / 'injected'}; true",
            f"PROJECT_ROOT={project.parent}",
        ),
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert all(not path.exists() for path in removed)
    assert all(path.exists() for path in preserved)
    assert outside_sentinel.read_text(encoding="utf-8") == "keep"
    assert not (project.parent / "injected").exists()


def test_clean_unlinks_allowlisted_symlink_without_following_it(
    project: Path,
) -> None:
    outside_directory = project.parent / "outside-target"
    outside_directory.mkdir()
    outside_sentinel = outside_directory / "sentinel"
    outside_sentinel.write_text("keep", encoding="utf-8")
    target_link = project / "transform/dbt/target"
    target_link.symlink_to(outside_directory, target_is_directory=True)

    result = _run_make(project, "clean-artifacts")

    assert result.returncode == 0, result.stdout + result.stderr
    assert not target_link.exists()
    assert not target_link.is_symlink()
    assert outside_sentinel.read_text(encoding="utf-8") == "keep"


def test_clean_refuses_allowlisted_path_reached_through_outside_symlink(
    project: Path,
) -> None:
    shutil.rmtree(project / "transform/dbt")
    outside_dbt = project.parent / "outside-dbt"
    outside_target = project.parent / "outside-target"
    outside_dbt.mkdir()
    outside_target.mkdir()
    sentinel = outside_target / "sentinel"
    sentinel.write_text("keep", encoding="utf-8")
    target_link = outside_dbt / "target"
    target_link.symlink_to(outside_target, target_is_directory=True)
    (project / "transform/dbt").symlink_to(
        outside_dbt,
        target_is_directory=True,
    )

    result = _run_make(project, "clean-artifacts")

    assert result.returncode != 0
    assert target_link.is_symlink()
    assert sentinel.read_text(encoding="utf-8") == "keep"


def test_rebuild_cleans_before_running_complete_pipeline(project: Path) -> None:
    log = project.parent / "rebuild.log"
    stale_target = project / "transform/dbt/target/stale"
    stale_target.parent.mkdir(parents=True)
    stale_target.write_text("stale", encoding="utf-8")

    result = _run_make(
        project,
        "rebuild",
        environment=_log_environment(project, log),
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert not stale_target.exists()
    assert log.read_text(encoding="utf-8").splitlines() == [
        "generate",
        "load",
        "transform",
        "strict-transform",
        "test",
    ]


def test_real_pipeline_core_is_idempotent_without_pytest_recursion(
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "real project with spaces"
    project_root.mkdir()
    shutil.copy2(MAKEFILE, project_root / "Makefile")
    shutil.copytree(ROOT / "ingestion", project_root / "ingestion")
    shutil.copytree(
        ROOT / "transform",
        project_root / "transform",
        ignore=shutil.ignore_patterns("target", "logs", "dbt_packages", "packages"),
    )
    shutil.copytree(ROOT / "scripts", project_root / "scripts")
    (project_root / "data/raw").mkdir(parents=True)
    (project_root / ".venv").symlink_to(ROOT / ".venv", target_is_directory=True)

    first = _run_make(project_root, "pipeline-core")
    assert first.returncode == 0, first.stdout + first.stderr
    database = project_root / "data/event_pipeline_starter.duckdb"
    with duckdb.connect(str(database), read_only=True) as connection:
        assert connection.execute("select count(*) from raw.events").fetchone() == (
            49_970,
        )
        assert connection.execute(
            "select count(*) from analytics_marts.fct_events"
        ).fetchone() == (49_950,)

    second = _run_make(project_root, "pipeline-core")
    assert second.returncode == 0, second.stdout + second.stderr
    with duckdb.connect(str(database), read_only=True) as connection:
        assert connection.execute("select count(*) from raw.events").fetchone() == (
            49_970,
        )
        assert connection.execute(
            "select count(*) from analytics_marts.fct_events"
        ).fetchone() == (49_950,)
