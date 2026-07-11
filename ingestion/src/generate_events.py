from __future__ import annotations

import argparse
import os
import random
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence, TextIO, cast

import pandas as pd
from faker import Faker


DEFAULT_OUTPUT = Path("data/raw/events.jsonl")
DEFAULT_COUNT = 50_000
DEFAULT_SEED = 20240229

EVENT_TYPES = ("foreground", "impression", "interaction", "completion")
APPLICATION_IDS = ("web", "ios", "android", "tv")
COUNTRY_CODES = ("AU", "BR", "CA", "DE", "GB", "IN", "JP", "US")
CONTENT_TYPES = ("article", "audio", "live", "video")
INVALID_EVENT_TYPE = "invalid_event_type"

_HISTORICAL_START = int(
    datetime(2020, 1, 1, tzinfo=timezone.utc).timestamp()
)
_HISTORICAL_END = int(
    datetime(2024, 12, 31, 23, 59, 59, tzinfo=timezone.utc).timestamp()
)
_FUTURE_START = int(datetime(2099, 1, 1, tzinfo=timezone.utc).timestamp())
_FUTURE_END = int(
    datetime(2099, 12, 31, 23, 59, 59, tzinfo=timezone.utc).timestamp()
)


@dataclass(frozen=True)
class AnomalyCounts:
    duplicate_event_ids: int = 20
    null_event_ids: int = 10
    invalid_event_types: int = 10
    future_timestamps: int = 10

    @property
    def total(self) -> int:
        return (
            self.duplicate_event_ids
            + self.null_event_ids
            + self.invalid_event_types
            + self.future_timestamps
        )

    @property
    def minimum_rows(self) -> int:
        typed_anomalies = self.invalid_event_types + self.future_timestamps
        return (
            self.duplicate_event_ids
            + self.null_event_ids
            + max(self.duplicate_event_ids, typed_anomalies)
        )


ANOMALY_COUNTS = AnomalyCounts()


@dataclass(frozen=True)
class GenerationSummary:
    output_path: Path
    rows: int
    seed: int
    anomalies: AnomalyCounts


def _serialize_jsonl(frame: pd.DataFrame, stream: TextIO) -> None:
    frame.to_json(
        stream,
        orient="records",
        lines=True,
        force_ascii=False,
    )


def _fsync(file_descriptor: int) -> None:
    os.fsync(file_descriptor)


def _replace(source: Path, destination: Path) -> None:
    os.replace(source, destination)


@dataclass(frozen=True)
class AtomicWriteOperations:
    serialize: Callable[[pd.DataFrame, TextIO], None] = _serialize_jsonl
    fsync: Callable[[int], None] = _fsync
    replace: Callable[[Path, Path], None] = _replace


def generate_events(
    output: Path | str = DEFAULT_OUTPUT,
    count: int = DEFAULT_COUNT,
    seed: int = DEFAULT_SEED,
) -> GenerationSummary:
    """Generate one JSONL record per event, including fixed anomaly groups."""
    anomalies = ANOMALY_COUNTS
    if count < anomalies.minimum_rows:
        raise ValueError(
            f"count {count} is too small; at least {anomalies.minimum_rows} rows "
            f"are required to create {anomalies.duplicate_event_ids} distinct "
            "original event IDs while preserving all disjoint anomaly groups"
        )

    output_path = Path(output)
    frame = _build_events(count=count, seed=seed, anomalies=anomalies)
    _atomic_write_jsonl(frame, output_path)
    return GenerationSummary(
        output_path=output_path,
        rows=count,
        seed=seed,
        anomalies=anomalies,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate deterministic synthetic event JSONL data."
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args(argv)

    try:
        summary = generate_events(
            output=args.output,
            count=args.count,
            seed=args.seed,
        )
    except ValueError as error:
        parser.error(str(error))

    anomalies = summary.anomalies
    print(
        f"output={summary.output_path} rows={summary.rows} seed={summary.seed} "
        f"duplicates={anomalies.duplicate_event_ids} "
        f"null_ids={anomalies.null_event_ids} "
        f"invalid_types={anomalies.invalid_event_types} "
        f"future_timestamps={anomalies.future_timestamps}"
    )
    return 0


def _build_events(
    count: int,
    seed: int,
    anomalies: AnomalyCounts,
) -> pd.DataFrame:
    random_values = random.Random(seed)
    fake = Faker()
    fake.seed_instance(seed)

    base_count = count - anomalies.duplicate_event_ids
    historical_timestamps = [
        _iso_timestamp(
            random_values.randint(_HISTORICAL_START, _HISTORICAL_END)
        )
        for _ in range(base_count)
    ]
    frame = pd.DataFrame(
        {
            "event_id": [fake.unique.uuid4() for _ in range(base_count)],
            "event_timestamp": historical_timestamps,
            "user_id": [
                f"user_{random_values.randint(1, 5_000):05d}"
                for _ in range(base_count)
            ],
            "application_id": [
                random_values.choice(APPLICATION_IDS) for _ in range(base_count)
            ],
            "event_type": [
                random_values.choice(EVENT_TYPES) for _ in range(base_count)
            ],
            "country_code": [
                random_values.choice(COUNTRY_CODES) for _ in range(base_count)
            ],
            "content_type": [
                random_values.choice(CONTENT_TYPES) for _ in range(base_count)
            ],
            "success": [
                bool(random_values.getrandbits(1)) for _ in range(base_count)
            ],
        }
    )

    null_end = anomalies.null_event_ids
    invalid_end = null_end + anomalies.invalid_event_types
    future_end = invalid_end + anomalies.future_timestamps
    duplicate_start = null_end
    duplicate_end = duplicate_start + anomalies.duplicate_event_ids

    frame.loc[frame.index[:null_end], "event_id"] = None
    frame.loc[frame.index[null_end:invalid_end], "event_type"] = (
        INVALID_EVENT_TYPE
    )
    frame.loc[frame.index[invalid_end:future_end], "event_timestamp"] = [
        _iso_timestamp(random_values.randint(_FUTURE_START, _FUTURE_END))
        for _ in range(anomalies.future_timestamps)
    ]

    duplicate_rows = frame.iloc[duplicate_start:duplicate_end].copy()
    duplicate_rows["event_type"] = [
        random_values.choice(EVENT_TYPES)
        for _ in range(anomalies.duplicate_event_ids)
    ]
    duplicate_rows["event_timestamp"] = historical_timestamps[
        : anomalies.duplicate_event_ids
    ]

    return pd.concat([frame, duplicate_rows], ignore_index=True)


def _iso_timestamp(epoch_seconds: int) -> str:
    return datetime.fromtimestamp(epoch_seconds, tz=timezone.utc).isoformat()


def _atomic_write_jsonl(
    frame: pd.DataFrame,
    output: Path,
    *,
    operations: AtomicWriteOperations = AtomicWriteOperations(),
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output.parent,
            prefix=f".{output.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            operations.serialize(frame, cast(TextIO, temporary_file))
            temporary_file.flush()
            operations.fsync(temporary_file.fileno())
        operations.replace(temporary_path, output)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


if __name__ == "__main__":
    raise SystemExit(main())
