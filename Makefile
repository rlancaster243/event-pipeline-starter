PYTHON ?= python3.12
PROJECT_ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
DUCKDB_PATH ?= $(PROJECT_ROOT)/data/event_pipeline_starter.duckdb

.PHONY: setup lock structural-validation typecheck dbt-debug clean-artifacts

setup:
	@if ! $(PYTHON) -m venv .venv; then \
		printf '%s\n' \
			"error: $(PYTHON) could not create .venv with pip." \
			"Install Python venv/ensurepip support and retry." \
			"Debian/Ubuntu: sudo apt-get install python3.12-venv" >&2; \
		exit 1; \
	fi
	.venv/bin/python -m pip install --upgrade pip
	.venv/bin/python -m pip install --requirement requirements.txt

lock:
	@test -x .venv/bin/pip-compile || (echo "error: pip-compile is unavailable; run 'make setup' first." >&2; exit 1)
	.venv/bin/pip-compile --strip-extras --resolver=backtracking --output-file=requirements.txt requirements.in

structural-validation:
	$(PYTHON) tests/unit/test_project_structure.py
	$(PYTHON) tests/integration/test_project_layout.py

typecheck:
	.venv/bin/mypy --strict ingestion/src ingestion/tests --explicit-package-bases

dbt-debug:
	DUCKDB_PATH="$(DUCKDB_PATH)" .venv/bin/dbt debug --project-dir transform/dbt --profiles-dir transform/dbt

clean-artifacts:
	rm -rf .pytest_cache transform/dbt/target transform/dbt/logs transform/dbt/dbt_packages transform/dbt/packages transform/dbt/.user.yml
	find ingestion tests -type d -name __pycache__ -prune -exec rm -rf {} +
	find data -type f \( -name '*.jsonl' -o -name '*.duckdb' -o -name '*.duckdb.wal' \) -delete
