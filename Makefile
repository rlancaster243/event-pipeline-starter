.PHONY: setup lock structural-validation typecheck dbt-debug generate load transform strict-transform test clean-artifacts clean pipeline-core pipeline rebuild

setup:
	"python3.12" "./scripts/project_tasks.py" setup

lock:
	"./.venv/bin/python" "./scripts/project_tasks.py" lock

structural-validation:
	"./.venv/bin/python" "./scripts/project_tasks.py" structural-validation

typecheck:
	"./.venv/bin/python" "./scripts/project_tasks.py" typecheck

dbt-debug:
	"./.venv/bin/python" "./scripts/project_tasks.py" dbt-debug

generate:
	"./.venv/bin/python" "./scripts/project_tasks.py" generate

load:
	"./.venv/bin/python" "./scripts/project_tasks.py" load

transform:
	"./.venv/bin/python" "./scripts/project_tasks.py" transform

strict-transform:
	"./.venv/bin/python" "./scripts/project_tasks.py" strict-transform

test:
	"./.venv/bin/python" "./scripts/project_tasks.py" test

clean-artifacts:
	"./.venv/bin/python" "./scripts/project_tasks.py" clean-artifacts

clean: clean-artifacts

# Core data work only; suitable for end-to-end checks that must not recurse into pytest.
pipeline-core:
	"./.venv/bin/python" "./scripts/project_tasks.py" pipeline-core

# Incremental by design: reruns deterministic generation and idempotent loading.
pipeline:
	"./.venv/bin/python" "./scripts/project_tasks.py" pipeline

# Explicit clean-state execution. This is the only aggregate target that cleans first.
rebuild:
	"./.venv/bin/python" "./scripts/project_tasks.py" rebuild
