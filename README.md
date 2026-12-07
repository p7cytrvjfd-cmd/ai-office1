# AI Office 2.0
Autonomous Cognitive Organization: independent Development and Design offices, governed by a deterministic Company OS and independent audit.

## Current milestone
Phase 1: persistent task lifecycle, fixed employee identities, authorization, transactional audit events. The first cognitive slice adds a provider-backed advisory meeting for the peer CEOs. See the verification record in PROGRESS.md.

Requires Python 3.11+. No third-party dependencies for this slice.

```sh
python -m unittest discover -s tests -v
python -m ai_office
```

The demo uses an in-memory SQLite database. Instantiate CompanyOS with a file path to persist state. Actor IDs are trusted internal service identities; an authenticated API must be added before exposing this service to users or models. No shell, network or deployment tools are enabled.

See [architecture](docs/architecture.md).

## CEO consultation

A local operator can run one advisory meeting on an existing task in a file-backed CompanyOS database. Each CEO receives the same goal and its own office mandate. Each reviews the same pair of saved initial proposals. The CLI reports agreement or escalation and prints both proposals and objections.

Create a local task and copy the printed ID:

```sh
python -c "from ai_office import CompanyOS; c=CompanyOS('office.db'); print(c.create_task('owner','Define acceptance criteria for keyboard navigation','designer')); c.close()"
```

For an authorized live run, configure OPENAI_API_KEY in the process environment and replace TASK_ID, DEV_MODEL and DESIGN_MODEL with the task ID and explicit Chat Completions model IDs. The goal and shared proposals will be sent to OpenAI. Use only content approved for that provider.

```sh
python -m ai_office.council --db office.db --task TASK_ID --dev-model DEV_MODEL --design-model DESIGN_MODEL --allow-provider-calls
```

The CLI limits each meeting to four requests, 512 completion tokens per request, a 32 KiB instruction-and-prompt limit and a 30-second socket timeout. CLI retries default to zero. These are request limits, not a currency budget. Successful turns record the resolved model and reported token usage. A failed request may have unknown billable usage. A terminal result can be read again with the same task and routes. An interrupted in-flight call blocks replay until an operator investigates its outcome. Keep the database private.

Offline verification uses the unittest command above. To explicitly authorize the one-request live gateway test, set AI_OFFICE_LIVE_TEST=1, OPENAI_API_KEY and AI_OFFICE_TEST_MODEL before running the suite.
