from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[2]
DBT_PROJECT = ROOT / "transform" / "dbt"


def _dbt_list(
    tmp_path: Path, *selection: str
) -> set[tuple[str, str]]:
    environment = os.environ.copy()
    environment["DUCKDB_PATH"] = str(tmp_path / "relations.duckdb")
    result = subprocess.run(
        [
            str(ROOT / ".venv" / "bin" / "dbt"),
            "list",
            "--quiet",
            "--project-dir",
            str(DBT_PROJECT),
            "--profiles-dir",
            str(DBT_PROJECT),
            *selection,
            "--output",
            "json",
            "--output-keys",
            "unique_id",
            "resource_type",
        ],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    return {
        (row["unique_id"], row["resource_type"])
        for row in map(json.loads, result.stdout.splitlines())
    }


def test_dbt_relations_include_target_and_layer_schemas(tmp_path: Path) -> None:
    environment = os.environ.copy()
    environment["DUCKDB_PATH"] = str(tmp_path / "relations.duckdb")

    result = subprocess.run(
        [
            str(ROOT / ".venv" / "bin" / "dbt"),
            "list",
            "--quiet",
            "--project-dir",
            str(DBT_PROJECT),
            "--profiles-dir",
            str(DBT_PROJECT),
            "--select",
            "*",
            "--resource-type",
            "model",
            "--output",
            "json",
            "--output-keys",
            "name",
            "schema",
            "relation_name",
        ],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    relations = {
        row["name"]: (row["schema"], row["relation_name"])
        for row in map(json.loads, result.stdout.splitlines())
    }

    assert relations == {
        "stg_events": (
            "analytics_staging",
            '"relations"."analytics_staging"."stg_events"',
        ),
        "int_valid_events": (
            "analytics_intermediate",
            '"relations"."analytics_intermediate"."int_valid_events"',
        ),
        "dim_users": (
            "analytics_marts",
            '"relations"."analytics_marts"."dim_users"',
        ),
        "fct_events": (
            "analytics_marts",
            '"relations"."analytics_marts"."fct_events"',
        ),
        "agg_daily_engagement": (
            "analytics_marts",
            '"relations"."analytics_marts"."agg_daily_engagement"',
        ),
    }


def test_strict_selector_excludes_only_source_anomaly_observation(
    tmp_path: Path,
) -> None:
    all_resources = _dbt_list(tmp_path, "--select", "*")
    strict_resources = _dbt_list(tmp_path, "--selector", "strict_build")
    excluded = all_resources - strict_resources

    assert len(excluded) == 1
    excluded_id, excluded_type = excluded.pop()
    assert excluded_type == "test"
    assert (
        "accepted_values_stg_events_event_type__foreground__impression__"
        "interaction__completion" in excluded_id
    )
    assert any(
        "accepted_values_int_valid_events_event_type" in unique_id
        for unique_id, _ in strict_resources
    )
    assert any(
        unique_id.endswith(".no_future_events")
        for unique_id, _ in strict_resources
    )
