from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[2]
WORKFLOW = ROOT / ".github/workflows/pipeline.yml"
DECISION = ROOT / "docs/decisions/0001-local-warehouse-and-orchestration.md"
GENERATED_DOCS = (
    ROOT / "docs/problem-statement.md",
    ROOT / "docs/source-inventory.md",
    ROOT / "docs/architecture.md",
    ROOT / "docs/data-contracts.md",
    ROOT / "docs/data-model.md",
    ROOT / "docs/runbook.md",
    ROOT / "docs/learning-journal.md",
)
PRIMARY_DOCUMENTATION = (ROOT / "README.md", *GENERATED_DOCS, DECISION)
GENERATED_DIRECTORY_NAMES = {
    ".venv",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "__pycache__",
    "dbt_packages",
    "logs",
    "packages",
    "target",
}


def _validate_project_path(path: Path, root: Path = ROOT) -> None:
    if root.is_symlink():
        raise ValueError(f"Project root must not be a symlink: {root}")
    resolved_root = root.resolve(strict=True)
    relative_path = path.relative_to(root)
    current = root
    for component in relative_path.parts:
        current /= component
        if current.is_symlink():
            raise ValueError(f"Project path must not use symlinks: {relative_path}")
    resolved_path = path.resolve(strict=True)
    if not resolved_path.is_relative_to(resolved_root):
        raise ValueError(f"Project path resolves outside project: {relative_path}")


def _read_project_file(path: Path, root: Path = ROOT) -> str:
    _validate_project_path(path, root)
    if not path.is_file():
        raise ValueError(f"Project guidance path is not a file: {path.relative_to(root)}")
    return path.read_text(encoding="utf-8")


def _guidance_files(root: Path = ROOT) -> tuple[Path, ...]:
    _validate_project_path(root, root)
    guidance: list[Path] = []

    def visit(directory: Path) -> None:
        for path in directory.iterdir():
            relative_path = path.relative_to(root)
            if GENERATED_DIRECTORY_NAMES.intersection(relative_path.parts):
                continue
            _validate_project_path(path, root)
            if path.is_dir():
                visit(path)
            elif path.suffix.lower() in {".md", ".yml", ".yaml"}:
                guidance.append(path)

    visit(root)
    return tuple(guidance)


def test_standalone_workflow_is_safe_and_runs_clean_state_pipeline() -> None:
    workflow_text = _read_project_file(WORKFLOW)
    document = yaml.safe_load(workflow_text)
    job = document["jobs"]["pipeline"]
    steps = job["steps"]

    assert document["permissions"] == {"contents": "read"}
    assert document["concurrency"]["cancel-in-progress"] is True
    assert job["timeout-minutes"] == 30
    assert job["runs-on"] == "ubuntu-latest"
    assert not re.search(r"\bsecrets\.", workflow_text)
    assert [step["uses"] for step in steps if "uses" in step] == [
        "actions/checkout@9c091bb21b7c1c1d1991bb908d89e4e9dddfe3e0",
        "actions/setup-python@ece7cb06caefa5fff74198d8649806c4678c61a1",
    ]
    assert "# actions/checkout v7.0.0" in workflow_text
    assert "# actions/setup-python v6.3.0" in workflow_text
    action_references = re.findall(r"(?m)^\s*uses:\s*[^@\s]+@([0-9a-f]+)\s*$", workflow_text)
    assert action_references
    assert all(len(reference) == 40 for reference in action_references)
    setup_python = next(
        step
        for step in steps
        if step.get("uses") == "actions/setup-python@ece7cb06caefa5fff74198d8649806c4678c61a1"
    )
    assert setup_python["with"] == {
        "python-version": "3.12",
        "cache": "pip",
        "cache-dependency-path": "requirements.txt",
    }
    commands = "\n".join(step.get("run", "") for step in steps)
    assert "make setup" in commands
    assert "make rebuild" in commands
    assert "requirements.txt" in workflow_text


def test_readme_covers_operation_results_quality_and_export_boundary() -> None:
    readme = _read_project_file(ROOT / "README.md")
    required_sections = (
        "## Problem",
        "## Architecture",
        "## Model grains",
        "## Prerequisites and setup",
        "## Run and rebuild",
        "## Observed reference run",
        "## Quality controls",
        "## Limitations",
        "## Standalone export and CI",
    )
    for section in required_sections:
        assert section in readme
    for value in ("50,000", "49,970", "49,950", "4,998", "33,553"):
        assert value in readme
    for command in (
        "make setup",
        "make rebuild",
        "make pipeline",
        "make strict-transform",
        "make clean-artifacts",
    ):
        assert command in readme
    for link in (
        "docs/problem-statement.md",
        "docs/source-inventory.md",
        "docs/architecture.md",
        "docs/data-contracts.md",
        "docs/data-model.md",
        "docs/runbook.md",
        "docs/learning-journal.md",
        "docs/decisions/0001-local-warehouse-and-orchestration.md",
    ):
        assert f"]({link})" in readme


def test_data_contract_matches_loader_and_clean_layer_boundaries() -> None:
    contract = " ".join(_read_project_file(ROOT / "docs/data-contracts.md").split()).lower()

    assert "first occurrence of each `event_id`" in contract
    assert "rejected before staging" in contract
    assert "invalid event types and future timestamps" in contract
    assert "accepted into raw and staging" in contract
    assert "removed from intermediate and mart outputs" in contract
    assert "row-level rejections" in contract
    assert "do not fail the load" in contract


def test_runbook_distinguishes_rejected_rows_from_system_failures() -> None:
    runbook = " ".join(_read_project_file(ROOT / "docs/runbook.md").split())

    assert "Ordinary row-level rejections do not roll back or fail the load" in runbook
    assert "Database or system failures" in runbook
    assert "nonzero exit" in runbook
    assert "pre-run count unchanged" in runbook


def test_all_markdown_guidance_has_no_unresolved_markers() -> None:
    unresolved_marker = re.compile(r"(?mi)^\s*(?:[-*]\s*)?(?:TODO|TBD)(?:\s*:|\s*$)")
    for path in GENERATED_DOCS:
        text = _read_project_file(path)
        assert len(text.splitlines()) >= 12, path

    guidance = _guidance_files()
    assert guidance
    markdown_guidance = tuple(path for path in guidance if path.suffix.lower() == ".md")
    assert markdown_guidance
    for path in markdown_guidance:
        assert unresolved_marker.search(_read_project_file(path)) is None, path

    combined = "\n".join(_read_project_file(path) for path in markdown_guidance)
    assert "Observed reference run" in combined
    assert "Observed, not guaranteed" in combined


def test_airflow_guidance_states_exact_out_of_scope_boundary() -> None:
    for relative_path in (
        "orchestration/airflow/dags/README.md",
        "orchestration/airflow/tests/README.md",
    ):
        text = _read_project_file(ROOT / relative_path)
        assert "Airflow is not used and is intentionally out of scope" in text
        assert "placeholder" not in text.lower()


@pytest.mark.parametrize("target_kind", ["file", "directory"])
def test_guidance_discovery_rejects_symlinks_without_following_them(
    tmp_path: Path,
    target_kind: str,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside"
    if target_kind == "directory":
        outside.mkdir()
        (outside / "README.md").write_text("TODO: must not be read\n", encoding="utf-8")
        (project / "linked").symlink_to(outside, target_is_directory=True)
    else:
        outside.write_text("TODO: must not be read\n", encoding="utf-8")
        (project / "linked.md").symlink_to(outside)

    with pytest.raises(ValueError, match="must not use symlinks"):
        _guidance_files(project)


def test_documented_make_commands_and_decision_record_exist() -> None:
    makefile = _read_project_file(ROOT / "Makefile")
    targets = {match.group(1) for match in re.finditer(r"(?m)^([a-z][a-z0-9-]*):", makefile)}
    documented = "\n".join(_read_project_file(path) for path in PRIMARY_DOCUMENTATION)
    referenced_targets = set(re.findall(r"`make ([a-z][a-z0-9-]*)`", documented))

    assert referenced_targets <= targets
    text = _read_project_file(DECISION)
    for section in (
        "# ADR 0001:",
        "## Context",
        "## Options considered",
        "## Decision",
        "## Consequences",
    ):
        assert section in text
