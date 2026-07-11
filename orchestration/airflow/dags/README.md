# Airflow DAGs

Airflow is not used and is intentionally out of scope for Event Pipeline
Starter. The pipeline is orchestrated through the project Makefile and fixed
Python task runner. This directory contains no DAG implementation.

Introduce Airflow only after a documented scheduling, retry, or distributed
execution requirement changes the local orchestration decision.
