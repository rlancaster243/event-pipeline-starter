from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import FrozenInstanceError
from datetime import datetime
from pathlib import Path
from typing import TextIO

import pandas as pd
import pytest

from ingestion.src import generate_events as generator


ROOT = Path(__file__).parents[2]
EXPECTED_KEYS = {
    "event_id",
    "event_timestamp",
    "user_id",
    "application_id",
    "event_type",
    "country_code",
    "content_type",
    "success",
}
VALID_EVENT_TYPES = {"foreground", "impression", "interaction", "completion"}
VALID_APPLICATION_IDS = {"web", "ios", "android", "tv"}
VALID_CONTENT_TYPES = {"article", "audio", "live", "video"}
VALID_COUNTRY_CODES = {"AU", "BR", "CA", "DE", "GB", "IN", "JP", "US"}


def _read_records(path: Path) -> list[dict[str, object]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


def test_generate_events_writes_exact_schema_and_requested_count(tmp_path: Path) -> None:
    output = tmp_path / "events.jsonl"

    summary = generator.generate_events(output=output, count=50, seed=17)
    records = _read_records(output)

    assert len(records) == 50
    assert all(set(record) == EXPECTED_KEYS for record in records)
    assert summary.output_path == output
    assert summary.rows == 50
    assert summary.seed == 17


def test_function_defaults_to_50000_rows(tmp_path: Path) -> None:
    output = tmp_path / "events.jsonl"

    summary = generator.generate_events(output=output)

    assert summary.rows == 50_000
    assert len(output.read_bytes().splitlines()) == 50_000


def test_same_seed_is_byte_for_byte_reproducible(tmp_path: Path) -> None:
    first = tmp_path / "first.jsonl"
    second = tmp_path / "second.jsonl"

    generator.generate_events(output=first, count=80, seed=1234)
    generator.generate_events(output=second, count=80, seed=1234)

    assert first.read_bytes() == second.read_bytes()


def test_different_seeds_change_output(tmp_path: Path) -> None:
    first = tmp_path / "first.jsonl"
    second = tmp_path / "second.jsonl"

    generator.generate_events(output=first, count=80, seed=1234)
    generator.generate_events(output=second, count=80, seed=1235)

    assert first.read_bytes() != second.read_bytes()


def test_subprocess_output_is_stable_across_hash_seed_and_timezone(
    tmp_path: Path,
) -> None:
    digests: list[str] = []
    for name, hash_seed, timezone_name in (
        ("first.jsonl", "1", "UTC"),
        ("second.jsonl", "987654", "Pacific/Honolulu"),
    ):
        output = tmp_path / name
        environment = os.environ.copy()
        environment.update(PYTHONHASHSEED=hash_seed, TZ=timezone_name)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "ingestion.src.generate_events",
                "--output",
                str(output),
                "--count",
                "50",
                "--seed",
                "314159",
            ],
            cwd=ROOT,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        digests.append(hashlib.sha256(output.read_bytes()).hexdigest())

    assert digests[0] == digests[1]


def test_anomaly_groups_are_exact_and_disjoint(tmp_path: Path) -> None:
    output = tmp_path / "events.jsonl"
    generator.generate_events(output=output, count=100, seed=41)
    frame = pd.read_json(output, lines=True, dtype={"event_id": "string"})

    duplicate_extra = frame["event_id"].notna() & frame["event_id"].duplicated()
    null_id = frame["event_id"].isna()
    invalid_type = ~frame["event_type"].isin(VALID_EVENT_TYPES)
    timestamps = pd.to_datetime(frame["event_timestamp"], utc=True)
    future = timestamps >= pd.Timestamp("2099-01-01", tz="UTC")

    assert duplicate_extra.sum() == 20
    assert null_id.sum() == 10
    assert invalid_type.sum() == 10
    assert future.sum() == 10
    anomaly_masks = pd.concat(
        [duplicate_extra, null_id, invalid_type, future], axis=1
    )
    assert (anomaly_masks.sum(axis=1) <= 1).all()
    assert frame.loc[duplicate_extra, "event_id"].notna().all()


def test_anomaly_construction_and_summary_use_single_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    anomaly_counts = generator.AnomalyCounts(
        duplicate_event_ids=2,
        null_event_ids=1,
        invalid_event_types=1,
        future_timestamps=1,
    )
    monkeypatch.setattr(generator, "ANOMALY_COUNTS", anomaly_counts)
    output = tmp_path / "events.jsonl"

    summary = generator.generate_events(
        output=output,
        count=anomaly_counts.minimum_rows,
        seed=7,
    )
    frame = pd.read_json(output, lines=True, dtype={"event_id": "string"})
    timestamps = pd.to_datetime(frame["event_timestamp"], utc=True)

    assert summary.anomalies is anomaly_counts
    assert (frame["event_id"].notna() & frame["event_id"].duplicated()).sum() == 2
    assert frame["event_id"].isna().sum() == 1
    assert (~frame["event_type"].isin(VALID_EVENT_TYPES)).sum() == 1
    assert (timestamps >= pd.Timestamp("2099-01-01", tz="UTC")).sum() == 1


def test_default_minimum_row_boundary_is_enforced_before_output_mutation(
    tmp_path: Path,
) -> None:
    output = tmp_path / "events.jsonl"
    output.write_bytes(b"existing\n")

    assert generator.ANOMALY_COUNTS.minimum_rows == 50
    with pytest.raises(
        ValueError,
        match=r"count 49.*at least 50.*20 distinct original",
    ):
        generator.generate_events(output=output, count=49, seed=11)

    assert output.read_bytes() == b"existing\n"
    summary = generator.generate_events(output=output, count=50, seed=11)
    assert summary.rows == 50
    assert len(_read_records(output)) == 50


def test_custom_minimum_handles_more_duplicates_than_other_anomalies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    anomaly_counts = generator.AnomalyCounts(
        duplicate_event_ids=5,
        null_event_ids=1,
        invalid_event_types=1,
        future_timestamps=1,
    )
    monkeypatch.setattr(generator, "ANOMALY_COUNTS", anomaly_counts)
    output = tmp_path / "events.jsonl"
    output.write_bytes(b"existing\n")

    assert anomaly_counts.minimum_rows == 11
    with pytest.raises(
        ValueError,
        match=r"count 10.*at least 11.*5 distinct original",
    ):
        generator.generate_events(output=output, count=10, seed=5)
    assert output.read_bytes() == b"existing\n"

    generator.generate_events(output=output, count=11, seed=5)
    frame = pd.read_json(output, lines=True, dtype={"event_id": "string"})
    duplicate_extra = frame["event_id"].notna() & frame["event_id"].duplicated()
    null_id = frame["event_id"].isna()
    invalid_type = ~frame["event_type"].isin(VALID_EVENT_TYPES)
    timestamps = pd.to_datetime(frame["event_timestamp"], utc=True)
    future = timestamps >= pd.Timestamp("2099-01-01", tz="UTC")
    assert len(frame) == 11
    assert duplicate_extra.sum() == 5
    assert null_id.sum() == 1
    assert invalid_type.sum() == 1
    assert future.sum() == 1
    assert (
        pd.concat(
            [duplicate_extra, null_id, invalid_type, future],
            axis=1,
        ).sum(axis=1)
        <= 1
    ).all()


def test_custom_minimum_handles_more_typed_anomalies_than_duplicates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    anomaly_counts = generator.AnomalyCounts(
        duplicate_event_ids=2,
        null_event_ids=1,
        invalid_event_types=4,
        future_timestamps=3,
    )
    monkeypatch.setattr(generator, "ANOMALY_COUNTS", anomaly_counts)
    output = tmp_path / "events.jsonl"
    output.write_bytes(b"existing\n")

    assert anomaly_counts.minimum_rows == 10
    with pytest.raises(
        ValueError,
        match=r"count 9.*at least 10.*2 distinct original",
    ):
        generator.generate_events(output=output, count=9, seed=6)
    assert output.read_bytes() == b"existing\n"

    generator.generate_events(output=output, count=10, seed=6)
    frame = pd.read_json(output, lines=True, dtype={"event_id": "string"})
    duplicate_extra = frame["event_id"].notna() & frame["event_id"].duplicated()
    null_id = frame["event_id"].isna()
    invalid_type = ~frame["event_type"].isin(VALID_EVENT_TYPES)
    timestamps = pd.to_datetime(frame["event_timestamp"], utc=True)
    future = timestamps >= pd.Timestamp("2099-01-01", tz="UTC")
    assert len(frame) == 10
    assert duplicate_extra.sum() == 2
    assert null_id.sum() == 1
    assert invalid_type.sum() == 4
    assert future.sum() == 3
    assert (
        pd.concat(
            [duplicate_extra, null_id, invalid_type, future],
            axis=1,
        ).sum(axis=1)
        <= 1
    ).all()


def test_values_follow_declared_domains_and_types(tmp_path: Path) -> None:
    output = tmp_path / "events.jsonl"
    generator.generate_events(output=output, count=100, seed=9)
    records = _read_records(output)

    for record in records:
        assert record["event_id"] is None or isinstance(record["event_id"], str)
        assert isinstance(record["user_id"], str)
        assert record["application_id"] in VALID_APPLICATION_IDS
        assert isinstance(record["event_type"], str)
        assert record["country_code"] in VALID_COUNTRY_CODES
        assert record["content_type"] in VALID_CONTENT_TYPES
        assert isinstance(record["success"], bool)
        timestamp_value = record["event_timestamp"]
        assert isinstance(timestamp_value, str)
        timestamp = datetime.fromisoformat(timestamp_value)
        assert timestamp.tzinfo is not None
        if timestamp.year != 2099:
            assert 2020 <= timestamp.year <= 2024


def test_count_below_anomaly_budget_preserves_existing_output(
    tmp_path: Path,
) -> None:
    output = tmp_path / "events.jsonl"
    original = b"existing output\n"
    output.write_bytes(original)

    with pytest.raises(ValueError, match="at least 50"):
        generator.generate_events(output=output, count=49, seed=1)

    assert output.read_bytes() == original


def test_atomic_write_cleans_up_after_serialization_failure(
    tmp_path: Path,
) -> None:
    output = tmp_path / "events.jsonl"
    output.write_bytes(b"existing\n")

    def fail_serialization(frame: pd.DataFrame, stream: TextIO) -> None:
        stream.write("partial")
        raise OSError("serialization failed")

    operations = generator.AtomicWriteOperations(serialize=fail_serialization)

    with pytest.raises(OSError, match="serialization failed"):
        generator._atomic_write_jsonl(
            pd.DataFrame([{"value": "replacement"}]),
            output,
            operations=operations,
        )

    assert output.read_bytes() == b"existing\n"
    assert list(tmp_path.glob(".events.jsonl.*.tmp")) == []


def test_atomic_write_cleans_up_after_fsync_failure(tmp_path: Path) -> None:
    output = tmp_path / "events.jsonl"
    output.write_bytes(b"existing\n")

    def fail_fsync(file_descriptor: int) -> None:
        raise OSError("fsync failed")

    operations = generator.AtomicWriteOperations(fsync=fail_fsync)

    with pytest.raises(OSError, match="fsync failed"):
        generator._atomic_write_jsonl(
            pd.DataFrame([{"value": "replacement"}]),
            output,
            operations=operations,
        )

    assert output.read_bytes() == b"existing\n"
    assert list(tmp_path.glob(".events.jsonl.*.tmp")) == []


def test_atomic_write_cleans_up_after_replace_failure(tmp_path: Path) -> None:
    output = tmp_path / "events.jsonl"
    output.write_bytes(b"existing\n")

    def fail_replace(source: Path, destination: Path) -> None:
        raise OSError("replace failed")

    operations = generator.AtomicWriteOperations(replace=fail_replace)

    with pytest.raises(OSError, match="replace failed"):
        generator._atomic_write_jsonl(
            pd.DataFrame([{"value": "replacement"}]),
            output,
            operations=operations,
        )

    assert output.read_bytes() == b"existing\n"
    assert list(tmp_path.glob(".events.jsonl.*.tmp")) == []


def test_summary_is_immutable_and_reports_anomaly_counts(tmp_path: Path) -> None:
    summary = generator.generate_events(
        output=tmp_path / "events.jsonl", count=50, seed=2
    )

    assert summary.anomalies.duplicate_event_ids == 20
    assert summary.anomalies.null_event_ids == 10
    assert summary.anomalies.invalid_event_types == 10
    assert summary.anomalies.future_timestamps == 10
    with pytest.raises(FrozenInstanceError):
        setattr(summary, "rows", 1)


def test_cli_uses_defaults_without_running_full_generation(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[Path, int, int]] = []

    def fake_generate_events(
        output: Path, count: int, seed: int
    ) -> generator.GenerationSummary:
        calls.append((output, count, seed))
        return generator.GenerationSummary(
            output_path=output,
            rows=count,
            seed=seed,
            anomalies=generator.AnomalyCounts(),
        )

    monkeypatch.setattr(generator, "generate_events", fake_generate_events)

    assert generator.main([]) == 0

    assert calls == [
        (generator.DEFAULT_OUTPUT, generator.DEFAULT_COUNT, generator.DEFAULT_SEED)
    ]
    stdout = capsys.readouterr().out
    assert "data/raw/events.jsonl" in stdout
    assert "rows=50000" in stdout
    assert f"seed={generator.DEFAULT_SEED}" in stdout
    assert "duplicates=20" in stdout
    assert "null_ids=10" in stdout
    assert "invalid_types=10" in stdout
    assert "future_timestamps=10" in stdout


def test_cli_honors_output_count_and_seed_overrides(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "cli-events.jsonl"

    assert generator.main(
        ["--output", str(output), "--count", "50", "--seed", "88"]
    ) == 0

    assert len(_read_records(output)) == 50
    stdout = capsys.readouterr().out
    assert str(output) in stdout
    assert "rows=50" in stdout
    assert "seed=88" in stdout
