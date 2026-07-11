from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping, Sequence

import duckdb


DEFAULT_INPUT = Path("data/raw/events.jsonl")
DEFAULT_DATABASE = Path("data/warehouse.duckdb")
STAGING_CHUNK_SIZE = 500

_STRING_FIELDS = (
    "event_id",
    "user_id",
    "application_id",
    "event_type",
    "country_code",
    "content_type",
)
_REQUIRED_FIELDS = frozenset((*_STRING_FIELDS, "event_timestamp", "success"))


@dataclass(frozen=True)
class LoadStatistics:
    rows_read: int
    rows_accepted: int
    rows_rejected: int
    duplicate_rows_skipped: int
    rows_currently_in_raw_events: int


@dataclass(frozen=True)
class Event:
    event_id: str
    event_timestamp: datetime
    user_id: str
    application_id: str
    event_type: str
    country_code: str
    content_type: str
    success: bool


class CleanupError(RuntimeError):
    """Raised when database cleanup fails after a successful load."""


def load_events(
    input_path: Path | str = DEFAULT_INPUT,
    database: Path | str = DEFAULT_DATABASE,
) -> LoadStatistics:
    source = Path(input_path)
    if not source.is_file():
        raise FileNotFoundError(f"Input file does not exist: {source}")

    database_path = Path(database)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(database_path))
    transaction_started = False
    try:
        connection.execute("BEGIN TRANSACTION")
        transaction_started = True
        _create_raw_events(connection)
        _create_staged_events(connection)
        rows_read = 0
        rows_rejected = 0
        staged_batch: list[tuple[object, ...]] = []

        with source.open(encoding="utf-8") as stream:
            for line in stream:
                rows_read += 1
                event = _parse_event(line)
                if event is None:
                    rows_rejected += 1
                else:
                    staged_batch.append(_staged_event_row(event, rows_read))
                    if len(staged_batch) == STAGING_CHUNK_SIZE:
                        _stage_events(connection, staged_batch)
                        staged_batch.clear()
        if staged_batch:
            _stage_events(connection, staged_batch)

        _create_first_staged_events(connection)
        (
            unique_input_rows,
            in_file_duplicates,
            existing_duplicates,
        ) = _count_staged_event_categories(connection)
        rows_accepted = unique_input_rows - existing_duplicates
        duplicate_rows_skipped = in_file_duplicates + existing_duplicates
        _insert_absent_staged_events(connection)

        current_rows_result = connection.execute(
            "SELECT COUNT(*) FROM raw.events"
        ).fetchone()
        if current_rows_result is None:
            raise RuntimeError("Could not count rows in raw.events")
        current_rows = current_rows_result[0]
        connection.execute("COMMIT")
        transaction_started = False
    except BaseException as primary_error:
        if transaction_started:
            try:
                connection.execute("ROLLBACK")
            except BaseException as rollback_error:
                primary_error.add_note(
                    "Additional failure while rolling back DuckDB transaction: "
                    f"{rollback_error}"
                )
        try:
            connection.close()
        except BaseException as close_error:
            primary_error.add_note(
                "Additional failure while closing DuckDB connection: "
                f"{close_error}"
            )
        raise
    try:
        connection.close()
    except BaseException as close_error:
        raise CleanupError(
            "Failed to close DuckDB connection after successful load: "
            f"{close_error}"
        ) from close_error

    return LoadStatistics(
        rows_read=rows_read,
        rows_accepted=rows_accepted,
        rows_rejected=rows_rejected,
        duplicate_rows_skipped=duplicate_rows_skipped,
        rows_currently_in_raw_events=current_rows,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load event JSONL into DuckDB.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args(argv)

    try:
        statistics = load_events(args.input, args.database)
    except Exception as error:
        print(f"Error: Failed to load events: {error}", file=sys.stderr)
        return 1

    print(f"Rows read: {statistics.rows_read}")
    print(f"Rows accepted: {statistics.rows_accepted}")
    print(f"Rows rejected: {statistics.rows_rejected}")
    print(f"Duplicate rows skipped: {statistics.duplicate_rows_skipped}")
    print(
        "Rows currently in raw.events: "
        f"{statistics.rows_currently_in_raw_events}"
    )
    return 0


def _create_raw_events(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute("CREATE SCHEMA IF NOT EXISTS raw")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS raw.events (
            event_id VARCHAR PRIMARY KEY,
            event_timestamp TIMESTAMPTZ NOT NULL,
            user_id VARCHAR NOT NULL,
            application_id VARCHAR NOT NULL,
            event_type VARCHAR NOT NULL,
            country_code VARCHAR NOT NULL,
            content_type VARCHAR NOT NULL,
            success BOOLEAN NOT NULL,
            ingested_at TIMESTAMPTZ NOT NULL
        )
        """
    )


def _create_staged_events(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute(
        """
        CREATE TEMPORARY TABLE staged_events (
            ordinal BIGINT NOT NULL,
            event_id VARCHAR NOT NULL,
            event_timestamp TIMESTAMPTZ NOT NULL,
            user_id VARCHAR NOT NULL,
            application_id VARCHAR NOT NULL,
            event_type VARCHAR NOT NULL,
            country_code VARCHAR NOT NULL,
            content_type VARCHAR NOT NULL,
            success BOOLEAN NOT NULL,
            ingested_at TIMESTAMPTZ NOT NULL
        )
        """
    )


def _create_first_staged_events(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    connection.execute(
        """
        CREATE TEMPORARY VIEW first_staged_events AS
        SELECT * EXCLUDE (occurrence)
        FROM (
            SELECT
                staged_events.*,
                ROW_NUMBER() OVER (
                    PARTITION BY event_id
                    ORDER BY ordinal
                ) AS occurrence
            FROM staged_events
        )
        WHERE occurrence = 1
        """
    )


def _parse_event(line: str) -> Event | None:
    if not line.strip():
        return None
    try:
        value = json.loads(line)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(value, dict):
        return None
    event = value
    if not _REQUIRED_FIELDS.issubset(event):
        return None
    if not _has_valid_scalar_types(event):
        return None

    timestamp_value = event["event_timestamp"]
    if not isinstance(timestamp_value, str):
        return None
    try:
        event_timestamp = datetime.fromisoformat(timestamp_value)
    except ValueError:
        return None
    if event_timestamp.tzinfo is None or event_timestamp.utcoffset() is None:
        return None

    return Event(
        event_id=event["event_id"],
        event_timestamp=event_timestamp,
        user_id=event["user_id"],
        application_id=event["application_id"],
        event_type=event["event_type"],
        country_code=event["country_code"],
        content_type=event["content_type"],
        success=event["success"],
    )


def _has_valid_scalar_types(event: Mapping[str, object]) -> bool:
    if any(not isinstance(event[field], str) for field in _STRING_FIELDS):
        return False
    event_id = event["event_id"]
    if not isinstance(event_id, str) or not event_id.strip():
        return False
    return isinstance(event["success"], bool)


def _staged_event_row(
    event: Event,
    ordinal: int,
) -> tuple[object, ...]:
    return (
        ordinal,
        event.event_id,
        event.event_timestamp,
        event.user_id,
        event.application_id,
        event.event_type,
        event.country_code,
        event.content_type,
        event.success,
        datetime.now(timezone.utc),
    )


def _stage_events(
    connection: duckdb.DuckDBPyConnection,
    rows: list[tuple[object, ...]],
) -> None:
    connection.executemany(
        """
        INSERT INTO staged_events (
            ordinal,
            event_id,
            event_timestamp,
            user_id,
            application_id,
            event_type,
            country_code,
            content_type,
            success,
            ingested_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


def _count_staged_event_categories(
    connection: duckdb.DuckDBPyConnection,
) -> tuple[int, int, int]:
    result = connection.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM first_staged_events),
            (
                (SELECT COUNT(*) FROM staged_events)
                - (SELECT COUNT(*) FROM first_staged_events)
            ),
            (
                SELECT COUNT(*)
                FROM first_staged_events AS staged
                INNER JOIN raw.events AS existing USING (event_id)
            )
        """
    ).fetchone()
    if result is None:
        raise RuntimeError("Could not calculate staged event statistics")
    return (int(result[0]), int(result[1]), int(result[2]))


def _insert_absent_staged_events(
    connection: duckdb.DuckDBPyConnection,
) -> None:
    connection.execute(
        """
        INSERT INTO raw.events (
            event_id,
            event_timestamp,
            user_id,
            application_id,
            event_type,
            country_code,
            content_type,
            success,
            ingested_at
        )
        SELECT
            staged.event_id,
            staged.event_timestamp,
            staged.user_id,
            staged.application_id,
            staged.event_type,
            staged.country_code,
            staged.content_type,
            staged.success,
            staged.ingested_at
        FROM first_staged_events AS staged
        ANTI JOIN raw.events AS existing USING (event_id)
        ORDER BY staged.ordinal
        """
    )


if __name__ == "__main__":
    raise SystemExit(main())
