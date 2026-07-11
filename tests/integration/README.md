# Integration tests

Run the initial standard-library layout check with
`python tests/integration/test_project_layout.py`. Test real boundaries with
disposable local dependencies and minimized data as integrations are added.
Document setup, isolation, cleanup, expected contracts, and commands. Keep
production services and credentials outside the test path.
