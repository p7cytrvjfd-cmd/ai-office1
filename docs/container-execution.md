# Container execution

The first profile runs `project_summary.py` as a JSON command-line program. It reads a list of task states from standard input and returns an object with integer `total`, `completed` and `blocked` counts. Three fixed cases cover empty, mixed and in-progress projects. The tests compare the program's answers on the host.

Use an existing project task and a source directory containing the initial `project_summary.py`. Select the profile before submitting the file change.

```sh
python -m ai_office.workspace --db office.db enqueue --task TASK_ID --root SOURCE_DIR --file project_summary.py --check python-project-summary
python -m ai_office.workspace --db office.db check --task TASK_ID --submission VERSION_ID --profile python-project-summary
```

Between these commands, use the workspace preview and run-one flow to submit the patch. The check command is a separate local action. It uses the current artifact from SQLite and stores a report for the auditor. A failed or missing required check blocks a positive verdict. After a Docker startup failure, repeat the check on the same submission. A recorded result is reused. A crashed runner's claim expires after three minutes.

Use the local Linux Docker Engine. On Windows, the adapter selects the installed Docker Desktop executable and Linux engine pipe. Provision the exact runtime image before running the check.

```sh
docker pull docker.io/library/python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
```

Each case uses a fresh container with no network or host mounts, a read-only filesystem, an unprivileged UID, dropped capabilities, limits on CPU, memory and processes, and time limits on execution. The adapter starts with a fresh Docker CLI configuration. The report retains exit codes and failure categories and hashes the input source, test cases and bootstrap. Guest output is bounded and discarded after the host checks the answer. The local Docker daemon and its runtime remain trusted.

Set `AI_OFFICE_TEST_DOCKER=1` to include the real container test in the unittest suite. The profile checks one file with a fixed input and output contract. The project dispatcher and general application builds remain separate.
