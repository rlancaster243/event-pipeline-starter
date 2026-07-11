from __future__ import annotations

import json
from dataclasses import FrozenInstanceError
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb
import pytest

from ingestion.src import generate_events as generator
from ingestion.src import load_events as loader


def _event(event_id: object = "event-1", **overrides: object) -> dict[str, object]:
    event: dict[str, object] = {
        "event_id": event_id,
        "event_timestamp": "2024-01-02T03:04:05+00:00",
        "user_id": "user-1",
        "application_id": "web",
        "event_type": "impression",
        "country_code": "US",
        "content_type": "article",
        "success": True,
    }
    event.update(overrides)
    return event


def _write_jsonl(path: Path, *records: object) -> None:
    path.write_text(
        "".join(f"{json.dumps(record)}\n" for record in records),
        encoding="utf-8",
    )


class _ConnectionProxy:
    def __init__(self, connection: duckdb.DuckDBPyConnection) -> None:
        self.connection = connection
        self.last_query = ""

    def execute(
        self, query: str, parameters: Any = None
    ) -> _ConnectionProxy:
        self.last_query = " ".join(query.lower().split())
        if parameters is None:
            self.connection.execute(query)
        else:
            self.connection.execute(query, parameters)
        return self

    def fetchone(self) -> tuple[Any, ...] | None:
        return self.connection.fetchone()

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self.connection.fetchall()

    def executemany(
        self, query: str, parameters: list[tuple[object, ...]]
    ) -> _ConnectionProxy:
        self.connection.executemany(query, parameters)
        return self

    def close(self) -> None:
        self.connection.close()


def test_missing_input_does_not_create_database(tmp_path: Path) -> None:
    input_path = tmp_path / "missing.jsonl"
    database_path = tmp_path / "nested" / "warehouse.duckdb"

    with pytest.raises(FileNotFoundError, match="Input file does not exist"):
        loader.load_events(input_path=input_path, database=database_path)

    assert not database_path.exists()
    assert not database_path.parent.exists()


def test_defaults_load_from_temporary_working_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    input_path = tmp_path / loader.DEFAULT_INPUT
    database_path = tmp_path / loader.DEFAULT_DATABASE
    input_path.parent.mkdir(parents=True)
    _write_jsonl(input_path, _event())

    function_statistics = loader.load_events()

    assert function_statistics == loader.LoadStatistics(1, 1, 0, 0, 1)
    assert database_path.exists()
    database_path.unlink()

    assert loader.main([]) == 0
    assert database_path.exists()
    assert capsys.readouterr().out.splitlines() == [
        "Rows read: 1",
        "Rows accepted: 1",
        "Rows rejected: 0",
        "Duplicate rows skipped: 0",
        "Rows currently in raw.events: 1",
    ]


def test_missing_required_column_is_rejected(tmp_path: Path) -> None:
    input_path = tmp_path / "events.jsonl"
    event = _event()
    del event["country_code"]
    _write_jsonl(input_path, event)

    statistics = loader.load_events(input_path, tmp_path / "warehouse.duckdb")

    assert statistics == loader.LoadStatistics(1, 0, 1, 0, 0)


def test_blank_malformed_and_non_object_json_are_rejected(tmp_path: Path) -> None:
    input_path = tmp_path / "events.jsonl"
    input_path.write_text('\n{"event_id":\n["not", "an", "object"]\n', encoding="utf-8")

    statistics = loader.load_events(input_path, tmp_path / "warehouse.duckdb")

    assert statistics == loader.LoadStatistics(3, 0, 3, 0, 0)


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("event_id", 123),
        ("user_id", 123),
        ("application_id", False),
        ("event_type", ["impression"]),
        ("country_code", {"code": "US"}),
        ("content_type", None),
        ("success", 1),
    ],
)
def test_wrong_scalar_types_are_rejected(
    tmp_path: Path, field: str, invalid_value: object
) -> None:
    input_path = tmp_path / "events.jsonl"
    _write_jsonl(input_path, _event(**{field: invalid_value}))

    statistics = loader.load_events(input_path, tmp_path / "warehouse.duckdb")

    assert statistics.rows_rejected == 1
    assert statistics.rows_currently_in_raw_events == 0


@pytest.mark.parametrize("event_id", [None, "", "   "])
def test_null_or_empty_event_id_is_rejected(
    tmp_path: Path, event_id: object
) -> None:
    input_path = tmp_path / "events.jsonl"
    _write_jsonl(input_path, _event(event_id=event_id))

    statistics = loader.load_events(input_path, tmp_path / "warehouse.duckdb")

    assert statistics.rows_rejected == 1


@pytest.mark.parametrize(
    "timestamp",
    ["2024-01-02T03:04:05", "not-a-timestamp", None, 1704164645],
)
def test_naive_unparseable_and_wrong_type_timestamps_are_rejected(
    tmp_path: Path, timestamp: object
) -> None:
    input_path = tmp_path / "events.jsonl"
    _write_jsonl(input_path, _event(event_timestamp=timestamp))

    statistics = loader.load_events(input_path, tmp_path / "warehouse.duckdb")

    assert statistics.rows_rejected == 1


def test_duplicate_within_file_retains_first_occurrence(tmp_path: Path) -> None:
    input_path = tmp_path / "events.jsonl"
    database_path = tmp_path / "warehouse.duckdb"
    _write_jsonl(
        input_path,
        _event("duplicate", event_type="first"),
        _event("duplicate", event_type="second"),
    )

    statistics = loader.load_events(input_path, database_path)

    assert statistics == loader.LoadStatistics(2, 1, 0, 1, 1)
    with duckdb.connect(str(database_path), read_only=True) as connection:
        assert connection.execute(
            "SELECT event_type FROM raw.events WHERE event_id = ?",
            ["duplicate"],
        ).fetchone() == ("first",)


def test_repeated_invocation_is_idempotent(tmp_path: Path) -> None:
    input_path = tmp_path / "events.jsonl"
    database_path = tmp_path / "warehouse.duckdb"
    _write_jsonl(input_path, _event("one"), _event("two"))

    first = loader.load_events(input_path, database_path)
    second = loader.load_events(input_path, database_path)

    assert first == loader.LoadStatistics(2, 2, 0, 0, 2)
    assert second == loader.LoadStatistics(2, 0, 0, 2, 2)


def test_existing_database_duplicates_are_skipped_while_new_rows_load(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "warehouse.duckdb"
    first_input = tmp_path / "first.jsonl"
    second_input = tmp_path / "second.jsonl"
    _write_jsonl(first_input, _event("existing", event_type="first"))
    _write_jsonl(
        second_input,
        _event("existing", event_type="replacement"),
        _event("new"),
    )
    loader.load_events(first_input, database_path)

    statistics = loader.load_events(second_input, database_path)

    assert statistics == loader.LoadStatistics(2, 1, 0, 1, 2)
    with duckdb.connect(str(database_path), read_only=True) as connection:
        assert connection.execute(
            "SELECT event_type FROM raw.events WHERE event_id = ?",
            ["existing"],
        ).fetchone() == ("first",)


def test_large_existing_table_is_deduplicated_without_fetching_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_path = tmp_path / "warehouse.duckdb"
    seed_input = tmp_path / "seed.jsonl"
    input_path = tmp_path / "events.jsonl"
    _write_jsonl(seed_input, _event("seed"))
    loader.load_events(seed_input, database_path)
    original_connect = duckdb.connect
    with original_connect(str(database_path)) as connection:
        connection.execute(
            """
            INSERT INTO raw.events
            SELECT
                'existing-' || range::VARCHAR,
                TIMESTAMPTZ '2024-01-02 03:04:05+00',
                'user', 'web', 'impression', 'US', 'article', TRUE,
                TIMESTAMPTZ '2024-01-02 03:04:06+00'
            FROM range(10000)
            """
        )
    _write_jsonl(
        input_path,
        _event("existing-9999"),
        _event("new", event_type="first"),
        _event("new", event_type="second"),
    )

    class NoWarehouseIdFetchConnection(_ConnectionProxy):
        def fetchall(self) -> list[tuple[Any, ...]]:
            if (
                self.last_query
                == "select event_id from raw.events"
            ):
                raise AssertionError("warehouse IDs were fetched into Python")
            return super().fetchall()

    def connect_without_id_fetch(
        database: str,
    ) -> NoWarehouseIdFetchConnection:
        return NoWarehouseIdFetchConnection(original_connect(database))

    monkeypatch.setattr(duckdb, "connect", connect_without_id_fetch)

    statistics = loader.load_events(input_path, database_path)

    assert statistics == loader.LoadStatistics(3, 1, 0, 2, 10_002)
    with original_connect(str(database_path), read_only=True) as connection:
        assert connection.execute(
            "SELECT event_type FROM raw.events WHERE event_id = ?",
            ["new"],
        ).fetchone() == ("first",)


def test_input_ids_are_staged_in_bounded_batches_and_first_occurrence_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    input_path = tmp_path / "events.jsonl"
    database_path = tmp_path / "warehouse.duckdb"
    records = [
        _event(f"event-{index}", event_type="first")
        for index in range(2_050)
    ]
    records.append(_event("event-0", event_type="second"))
    _write_jsonl(input_path, *records)
    original_connect = duckdb.connect
    batch_sizes: list[int] = []

    class BoundedBatchConnection(_ConnectionProxy):
        def executemany(
            self, query: str, parameters: list[tuple[object, ...]]
        ) -> BoundedBatchConnection:
            batch_sizes.append(len(parameters))
            super().executemany(query, parameters)
            return self

    def connect_with_batch_tracking(database: str) -> BoundedBatchConnection:
        return BoundedBatchConnection(original_connect(database))

    def forbid_python_id_set(*args: object, **kwargs: object) -> None:
        raise AssertionError("input event IDs accumulated in a Python set")

    monkeypatch.setattr(duckdb, "connect", connect_with_batch_tracking)
    monkeypatch.setitem(loader.__dict__, "set", forbid_python_id_set)

    statistics = loader.load_events(input_path, database_path)

    assert statistics == loader.LoadStatistics(2_051, 2_050, 0, 1, 2_050)
    assert len(batch_sizes) > 1
    assert max(batch_sizes) <= 1_000
    with original_connect(str(database_path), read_only=True) as connection:
        assert connection.execute(
            "SELECT event_type FROM raw.events WHERE event_id = ?",
            ["event-0"],
        ).fetchone() == ("first",)


def test_domain_anomalies_are_accepted_into_raw(tmp_path: Path) -> None:
    input_path = tmp_path / "events.jsonl"
    database_path = tmp_path / "warehouse.duckdb"
    _write_jsonl(
        input_path,
        _event("invalid-type", event_type="invalid_event_type"),
        _event("future", event_timestamp="2099-08-09T10:11:12+00:00"),
    )

    statistics = loader.load_events(input_path, database_path)

    assert statistics.rows_accepted == 2
    assert statistics.rows_rejected == 0


def test_schema_types_constraints_and_ingested_at(tmp_path: Path) -> None:
    input_path = tmp_path / "events.jsonl"
    database_path = tmp_path / "nested" / "warehouse.duckdb"
    _write_jsonl(input_path, _event())

    statistics = loader.load_events(input_path, database_path)

    assert database_path.exists()
    assert statistics.rows_currently_in_raw_events == 1
    with duckdb.connect(str(database_path)) as connection:
        columns = {
            row[1]: (row[2], row[3])
            for row in connection.execute(
                "PRAGMA table_info('raw.events')"
            ).fetchall()
        }
        assert columns == {
            "event_id": ("VARCHAR", True),
            "event_timestamp": ("TIMESTAMP WITH TIME ZONE", True),
            "user_id": ("VARCHAR", True),
            "application_id": ("VARCHAR", True),
            "event_type": ("VARCHAR", True),
            "country_code": ("VARCHAR", True),
            "content_type": ("VARCHAR", True),
            "success": ("BOOLEAN", True),
            "ingested_at": ("TIMESTAMP WITH TIME ZONE", True),
        }
        ingested_at_result = connection.execute(
            "SELECT ingested_at FROM raw.events"
        ).fetchone()
        assert ingested_at_result is not None
        ingested_at = ingested_at_result[0]
        assert isinstance(ingested_at, datetime)
        assert ingested_at.tzinfo is not None
        with pytest.raises(duckdb.ConstraintException):
            connection.execute(
                """
                INSERT INTO raw.events
                SELECT event_id, event_timestamp, user_id, application_id,
                       event_type, country_code, content_type, success, ingested_at
                FROM raw.events
                """
            )


def test_transaction_rolls_back_all_inserts_after_injected_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_path = tmp_path / "warehouse.duckdb"
    baseline_input = tmp_path / "baseline.jsonl"
    failing_input = tmp_path / "failing.jsonl"
    _write_jsonl(baseline_input, _event("baseline"))
    _write_jsonl(failing_input, _event("new-1"), _event("new-2"))
    loader.load_events(baseline_input, database_path)
    original_insert = loader._insert_absent_staged_events

    def fail_after_insert(connection: Any) -> None:
        original_insert(connection)
        raise duckdb.IOException("injected insert failure")

    monkeypatch.setattr(
        loader, "_insert_absent_staged_events", fail_after_insert
    )

    with pytest.raises(duckdb.IOException, match="injected insert failure"):
        loader.load_events(failing_input, database_path)

    with duckdb.connect(str(database_path), read_only=True) as connection:
        assert connection.execute(
            "SELECT event_id FROM raw.events ORDER BY event_id"
        ).fetchall() == [("baseline",)]


def test_rollback_and_close_failures_do_not_mask_primary_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    input_path = tmp_path / "events.jsonl"
    database_path = tmp_path / "warehouse.duckdb"
    _write_jsonl(input_path, _event())
    original_connect = duckdb.connect
    primary_error = duckdb.IOException("primary insert failure")

    class FailingCleanupConnection(_ConnectionProxy):
        def execute(
            self, query: str, parameters: Any = None
        ) -> FailingCleanupConnection:
            normalized_query = " ".join(query.lower().split())
            if normalized_query.startswith("insert into raw.events"):
                raise primary_error
            if normalized_query == "rollback":
                raise RuntimeError("rollback cleanup failure")
            super().execute(query, parameters)
            return self

        def close(self) -> None:
            self.connection.close()
            raise RuntimeError("close cleanup failure")

    def connect_with_cleanup_failures(
        database: str,
    ) -> FailingCleanupConnection:
        return FailingCleanupConnection(original_connect(database))

    monkeypatch.setattr(duckdb, "connect", connect_with_cleanup_failures)

    with pytest.raises(duckdb.IOException) as captured:
        loader.load_events(input_path, database_path)

    assert captured.value is primary_error
    notes = getattr(captured.value, "__notes__", [])
    assert any("rollback cleanup failure" in note for note in notes)
    assert any("close cleanup failure" in note for note in notes)


def test_close_failure_after_success_raises_actionable_cleanup_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    input_path = tmp_path / "events.jsonl"
    database_path = tmp_path / "warehouse.duckdb"
    _write_jsonl(input_path, _event())
    original_connect = duckdb.connect

    class CloseFailureConnection(_ConnectionProxy):
        def close(self) -> None:
            self.connection.close()
            raise RuntimeError("injected close failure")

    def connect_with_close_failure(database: str) -> CloseFailureConnection:
        return CloseFailureConnection(original_connect(database))

    monkeypatch.setattr(duckdb, "connect", connect_with_close_failure)

    with pytest.raises(
        loader.CleanupError,
        match=r"Failed to close DuckDB connection.*injected close failure",
    ):
        loader.load_events(input_path, database_path)


def test_statistics_are_immutable() -> None:
    statistics = loader.LoadStatistics(1, 1, 0, 0, 1)

    with pytest.raises(FrozenInstanceError):
        setattr(statistics, "rows_read", 2)


def test_cli_prints_required_labels_and_honors_overrides(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    input_path = tmp_path / "events.jsonl"
    database_path = tmp_path / "warehouse.duckdb"
    _write_jsonl(input_path, _event())

    exit_code = loader.main(
        ["--input", str(input_path), "--database", str(database_path)]
    )

    assert exit_code == 0
    assert capsys.readouterr().out.splitlines() == [
        "Rows read: 1",
        "Rows accepted: 1",
        "Rows rejected: 0",
        "Duplicate rows skipped: 0",
        "Rows currently in raw.events: 1",
    ]


def test_cli_missing_input_exits_nonzero_with_actionable_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "missing.jsonl"
    database_path = tmp_path / "warehouse.duckdb"

    exit_code = loader.main(
        ["--input", str(missing), "--database", str(database_path)]
    )

    captured = capsys.readouterr()
    assert exit_code != 0
    assert captured.out == ""
    assert "Input file does not exist" in captured.err
    assert str(missing) in captured.err
    assert not database_path.exists()


def test_cli_database_failure_exits_nonzero_with_actionable_stderr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    input_path = tmp_path / "events.jsonl"
    _write_jsonl(input_path, _event())

    def fail_load(*args: object, **kwargs: object) -> loader.LoadStatistics:
        raise duckdb.IOException("database is unavailable")

    monkeypatch.setattr(loader, "load_events", fail_load)

    exit_code = loader.main(["--input", str(input_path)])

    captured = capsys.readouterr()
    assert exit_code != 0
    assert captured.out == ""
    assert "Failed to load events" in captured.err
    assert "database is unavailable" in captured.err


def test_generated_50000_rows_load_idempotently(tmp_path: Path) -> None:
    input_path = tmp_path / "data" / "raw" / "events.jsonl"
    database_path = tmp_path / "data" / "warehouse.duckdb"
    generator.generate_events(output=input_path)

    first = loader.load_events(input_path, database_path)
    second = loader.load_events(input_path, database_path)

    assert first == loader.LoadStatistics(
        rows_read=50_000,
        rows_accepted=49_970,
        rows_rejected=10,
        duplicate_rows_skipped=20,
        rows_currently_in_raw_events=49_970,
    )
    assert second == loader.LoadStatistics(
        rows_read=50_000,
        rows_accepted=0,
        rows_rejected=10,
        duplicate_rows_skipped=49_990,
        rows_currently_in_raw_events=49_970,
    )
