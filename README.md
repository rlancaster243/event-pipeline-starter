# Event Pipeline Starter

Project slug: `event-pipeline-starter`

## Outcome

Build a small, inspectable event pipeline locally while learning explicit data
contracts, idempotent loading, and dimensional modeling.

## Stack and current scope

The project targets Python 3.12 with DuckDB, dbt-duckdb, pandas, Faker, and
pytest. Dependency intent lives in `requirements.in`; the resolved Python 3.12
environment, including pip-tools 7.5.3 for lock generation, is committed in
`requirements.txt`.

This first project and its Makefile support Linux and macOS with a POSIX shell
only.

This starter currently contains configuration and documentation only. The event
generator, loader, and dbt event models are intentionally deferred. Airflow is
not used; its directories are documentation-only stubs retained for the shared
project layout.

## Start here

1. Answer the prompts in `docs/problem-statement.md`.
2. Record source evidence in `docs/source-inventory.md`.
3. Define grain and ownership in `docs/data-contracts.md`.
4. Draw the smallest source-to-consumer path in `docs/architecture.md`.
5. Read the guidance in each `data/raw`, `data/interim`, and `data/processed`
   README before adding local data.

## Setup and checks

Install Python 3.12 before setup. Python must include `venv` and `ensurepip`;
on Debian or Ubuntu, install the OS prerequisite first:

```bash
sudo apt-get install python3.12-venv
```

Then run setup from this project directory:

```bash
make setup
```

Activate the environment from a POSIX shell:

```bash
. .venv/bin/activate
```

Run the standalone, project-local checks:

```bash
make structural-validation
python -m pytest
```

`make structural-validation` runs the local standard-library unit and
integration structure checks. It does not depend on the project factory.

When this project remains inside the factory repository, the factory-level
validator is an optional additional OS-command check. Run it separately from the
repository root:

```bash
python3 scripts/validate_project.py projects/event-pipeline-starter
```

## Updating dependencies

Edit `requirements.in`, activate the environment, then regenerate the committed
lock with the pinned pip-tools version installed by `make setup`:

```bash
make lock
```

The dbt profile reads only `DUCKDB_PATH`. The Makefile derives an absolute local
path, so no database server or credentials are required:

```bash
DUCKDB_PATH="$(pwd)/data/event_pipeline_starter.duckdb" \
  .venv/bin/dbt parse --project-dir transform/dbt --profiles-dir transform/dbt
make dbt-debug
```

Remove generated local artifacts without deleting guidance files:

```bash
make clean-artifacts
```

The structural checks use Python's standard-library `unittest`; pytest is ready
for pipeline tests in later tasks. `requirements-dev.txt` remains as a
compatibility entry point for the shared project validator and delegates to the
lock file.

## Safety

Use synthetic or minimized non-sensitive samples. Keep credentials in a local
ignored `.env`; `.env.example` contains names and explanations only.
