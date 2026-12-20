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

## Evidence-backed review

Create tasks with `require_artifact=True` to require stored bytes at every submission. Existing tasks can switch to this policy by calling `submit_artifact`. The following calls belong to separate trusted roles in the task lifecycle:

```python
task = company.create_task("owner", "Verify the keyboard navigation tests", "engineer",
                           require_artifact=True)
company.start("engineer", task)
submission = company.submit_artifact("engineer", task, test_report_bytes)
report = company.read_artifact("auditor", task, submission)
# After independently assessing the report, record the actual verdict and reason.
company.review("auditor", task, accepted, reason, submission=submission)
```

Company OS accepts up to 1 MiB per submission and retains earlier revisions. A positive review records the verified SHA-256 digest. Owner approval rechecks the digest against that review. A separate eligibility check on the report's claims still belongs to the auditor. Legacy reference-only tasks continue to use their original review contract.

For an authorized advisory model review of a UTF-8 artifact, the trusted local operator may run the following command before the auditor records the verdict. It sends the task goal and full selected text to OpenAI. Only use it with material approved for that provider. The combined request must fit the gateway's 32 KiB input limit.

```sh
python -m ai_office.audit --db office.db --task TASK_ID --submission VERSION_ID --model AUDIT_MODEL --allow-provider-calls
```

The audit CLI makes at most one model request per version. A supported or revise recommendation must quote a passage actually present in the evidence. An insufficient-evidence finding may omit the quote. The independent verdict and owner approval remain explicit operations.

## Кабинет владельца и граф

Запустите `python -m ai_office.portal --db office.db --open` из корня репозитория. В Windows для этого также есть Open-Office.cmd. Требуется Python 3.11+. Сервер открывается на случайном порту 127.0.0.1. Персональная ссылка в терминале предоставляет полномочия владельца до остановки процесса. Для остановки нажмите Ctrl+C. Передайте путь к существующей базе через --db, чтобы увидеть накопленные задачи.

«Организация» показывает отделы, пять зарегистрированных сотрудников и задачи. «Архитектура» показывает реализованные компоненты, их назначение, исходный код и зависимости. В графе задачи представлены участники, хронология, совещание, исходные позиции и рецензии CEO, версии материалов и результаты модельной оценки по мере появления записей в SQLite. Выберите узел для просмотра его данных. Кнопки связей переводят к соседним узлам. Мышь или касание перемещают карту за свободный фон, колесо и кнопки меняют масштаб. Поиск учитывает подпись и данные узла; «Найти» перебирает совпадения. Кнопка «Обновить» загружает текущее состояние базы.

Новые задачи из кабинета требуют артефакта. Действия владельца используют ту же проверку независимого вердикта и контрольной суммы, что и Company OS. Доступ к кабинету не запускает модели. Архитектурная карта описывает интеграции в коде; реальные обращения и расход токенов доступны в графах соответствующих задач.

## Checking whether CEOs adapt to changed facts

A council can receive an explicit decision brief through `--brief brief.json`. Supply only facts approved for the model provider. Use this mode for a bounded choice, with a map of fact IDs to statements and a map of option IDs to candidate actions. Ordinary open-ended consultations remain available. For example:

```json
{"facts":{"site":"A completed inspection must survive an offline restart."},"options":{"queue":"Persist locally until acknowledged.","receipt":"Submit directly and confirm a server receipt."}}
```

The runtime freezes the brief for that meeting. Each CEO selects a candidate, compares an alternative, cites a fact, describes the tradeoff and proposes a test with an observable failure condition. The same records are visible in the task graph. Each brief-enabled turn permits up to 768 completion tokens; standard turns retain the 512-token limit. Agreement records the peer decision and does not establish feasibility.

Inspect the paired evaluation cases offline with `python -m ai_office.evaluate cases`. For an explicitly authorized paid evaluation, set the API key in the environment and use a fresh database:

```sh
python -m ai_office.evaluate run --db evaluation.db --dev-model DEV_MODEL --design-model DESIGN_MODEL --allow-provider-calls
python -m ai_office.evaluate score --db evaluation.db
```

The run uses two independent meetings (up to eight calls, zero retries). The second command reads persisted answers without provider access. The evaluator checks whether each CEO independently selected the feasible option and cited the changing deployment fact in both cases. Missing pairs remain unscored. Read the actual tradeoffs and proposed experiments to judge their quality. This narrow public benchmark cannot establish general competence, creativity or improvement over a previous model.

## Intelligence Library and OpenRouter

In the owner portal, open «Библиотека» for the 35 research candidates, topic filters and the original top 15. New brief-enabled councils freeze one original AI Office practice for each CEO. See [library scope and experiments](docs/intelligence-library.md).

The council, advisory audit and paired evaluation CLIs accept `--provider openrouter`. Set OPENROUTER_API_KEY in the process environment and pass explicit OpenRouter model IDs. The default provider remains OpenAI. The router adapter uses its own credential, a fixed HTTPS origin, explicit token limits and disabled fallback routing. Send only material approved for the selected provider. The paired evaluation may make eight requests on a fresh database. Check provider prices and quotas before authorizing a run.
For a model supporting constrained JSON generation, pass --structured-output to evaluate run. The live GPT-4.1 / Claude Sonnet 4.6 pair and its observed limitations are recorded in PROGRESS.md.

## CEO Academy with GEPA

Install the optional optimizer in a project virtual environment with `python -m pip install -r requirements-academy.txt`. The portal and council work without this package. A local operator can start a paid experiment on the same database that the portal uses:

```sh
python -m ai_office.academy --db office.db train --actor dev-ceo --budget-usd 0.20 --allow-provider-calls
```

GEPA 0.1.4 proposes one revision to the selected CEO practice. Training and reflection use the gateway and GPT-4.1 mini. Two separate holdout cases compare it with the current practice via the council's initial-position request builder and validator. The database records per-request reservations and reported costs; the limit applies to one run. The report becomes a versioned evidence artifact. A candidate must be selected by GEPA, improve at least one holdout without a regression, pass independent artifact review and receive owner approval. Then the owner can run `python -m ai_office.academy --db office.db activate --task TASK_ID`. New brief-enabled meetings snapshot the active version. Restore the built-in practice with `python -m ai_office.academy --db office.db rollback --actor dev-ceo`. An interrupted experiment retains its ledger; starting train again authorizes a separate run.

The brief-enabled development role includes an adaptation of Superpowers verification-before-completion. The design role includes an adaptation of Anthropic webapp-testing. Source revisions travel with the frozen context. These text practices confer no shell or browser permissions. License notices are included in ai_office/intelligence_library.

### Footage editing and visual review

Use an isolated local directory, an existing queued design task, one source clip (2.5–60 s), a trusted FFmpeg binary and an OpenRouter key.

```sh
python -m ai_office.reel --db office.db --task TASK_ID --source input.mp4 --output reel-output --ffmpeg PATH_TO_FFMPEG --budget-usd 0.20 --allow-provider-calls
```

The editor receives eight timestamped thumbnails and selects a bounded cut list or specifies missing footage. The renderer accepts only validated time ranges and verifies dimensions, duration and decoding. A separate model reviews the rendered sample, or the original sample if reshooting was recommended. SQLite stores a versioned report and the file hash. The visual finding is advisory and leaves the task awaiting the existing independent verdict. Only thumbnails and the task brief go to the provider. Successful outputs and reported costs are recorded. An interrupted run remains visible in the journal and requires operator inspection before any further calls.

### Shot agent and footage intake

Generate a call sheet for the current reshoot evidence. It is scoped to one Reel submission and appears in the task graph. A completed plan can be exported again without inference. Use --retry-failed for at most one confirmed failure, keeping both attempts within the same per-submission allowance. A request still in flight blocks a duplicate.

```sh
python -m ai_office.shoot --db office.db --task TASK_ID --submission VERSION_ID --output shot-plan.json --allow-provider-calls
```

When the crew provides a portrait take, register it against the exact same version. This records duration, orientation and SHA-256 without invoking a provider. The editor or auditor still checks whether the footage actually demonstrates the action.

```sh
python -m ai_office.shoot --db office.db --task TASK_ID --submission VERSION_ID --take take.mp4 --ffmpeg PATH_TO_FFMPEG
```

After the auditor returns the original submission for revision, register the filmed take and pass the prior submission ID to the editor. Repeat the source path used for intake. The editor copies the file to a temporary workspace and checks its digest against the registered take before requesting inference. The new submission links back to the original version and the review still needs an independent verdict.

```sh
python -m ai_office.reel --db office.db --task TASK_ID --revision-of VERSION_ID --source take.mp4 --output reel-output --ffmpeg PATH_TO_FFMPEG --budget-usd 0.20 --allow-provider-calls
```

## Проекты и очередь исполнения

В ЛК создайте проект с брифом, добавьте задачу и выберите инженера или дизайнера. Задачи можно отфильтровать по проекту. В карточке задачи выберите «Поставить текстовый результат в очередь». Повторное добавление вернёт существующее задание. Остановка доступна в узле исполнения; она блокирует приём запоздавшего ответа. Если запрос уже ушёл провайдеру, он может завершиться и тарифицироваться.

Запустить одно задание из очереди для выбранной роли можно из корня репозитория:

```sh
python -m ai_office.worker --db office.db run-one --actor designer --provider openrouter --model MODEL_ID --allow-provider-calls
```

Режим run-one делает до одного запроса без автоматических повторов. Передаёт модели цель, бриф выбранного проекта, замечание аудитора и ограниченный отрывок предыдущей версии. Текстовый результат сохраняется как Markdown-артефакт и попадает на независимую проверку. Файлы кода и команды, упомянутые в тексте ответа, автоматически не выполняются. Статус, версия артефакта и доступный учёт токенов и стоимости отражаются в графе.

Для локальных операторов доступны подкоманды enqueue и abandon. При ошибке провайдера задача возвращается в исходную очередь или на доработку, и владелец может запустить новое задание. После прерванного процесса оператор сначала останавливает старый запуск, затем решает, начинать ли новый.

## Working with source files

A workspace job captures only operator-selected UTF-8 files. The model returns exact text replacements against that snapshot. The worker checks the allowed paths, matching text, size and syntax where supported. It submits a single versioned artifact with a diff, edited files and SHA-256 hashes. Existing sources are never overwritten by the worker. Use export to materialize the checked copy in a fresh directory.

```sh
python -m ai_office.workspace --db office.db enqueue --task TASK_ID --root . --file ai_office/portal_assets/style.css
python -m ai_office.workspace --db office.db preview --project PROJECT_ID --job JOB_ID --actor engineer
python -m ai_office.workspace --db office.db run-one --project PROJECT_ID --job JOB_ID --actor engineer --approve-sha256 PLAN_SHA256 --allow-provider-calls
python -m ai_office.workspace --db office.db export --task TASK_ID --submission VERSION_ID --directory .
```

The local owner runs preview after all prerequisites are approved. JOB_ID comes from enqueue. Review file paths and digests, the linked approved versions, expected model and browser profile before using the returned sha256. Configure the project budget first (see docs/budget.md). Use identical --model and --resolved-model options on both commands if the provider resolves an alias. The approval covers disclosure of the selected sources, goal, project brief, review comments and full approved text dependencies to OpenRouter. The request is limited to 18,000 UTF-8 bytes including instructions. Each job can reserve one attempt. A changed scope needs a new preview.

Queue ownership and reviewer approval use the same task lifecycle as the text worker. To attach the output of a trusted external check to the current version, use workspace record-check with --task, --submission, --name, --outcome and --report. The check is attributed to the operator. The workspace worker parses supported file formats without running generated code.

### Browser verification for portal CSS

Choose a profile when queuing the job. After the worker saves the submission, it launches Chromium, compares the original and submitted CSS against the portal markup, and attaches the measured result to that version. The workspace auditor receives the report on its next review. The independent verdict and owner approval are separate steps.

```sh
python -m ai_office.workspace --db office.db enqueue --task TASK_ID --root . --file ai_office/portal_assets/style.css --check portal-project-focus
python -m ai_office.workspace --db office.db preview --project PROJECT_ID --job JOB_ID --actor engineer
python -m ai_office.workspace --db office.db run-one --project PROJECT_ID --job JOB_ID --actor engineer --approve-sha256 PLAN_SHA256 --allow-provider-calls
python -m ai_office.workspace --db office.db check --task TASK_ID --submission VERSION_ID --profile portal-project-focus
```

The last command runs just the browser step for a saved version, including recovery if the browser was unavailable. It can also check a compatible submission from an older database. Repeating a completed check returns its stored report. A measured failure yields exit status 1. A check selected at enqueue must pass before that version can be accepted.

Both profiles render the bundled portal HTML with scripting disabled on an intercepted origin. The driver supplies the HTML and stylesheet in memory. At 1440px and 390px, `portal-responsive` checks horizontal overflow, selector visibility and keyboard reachability. `portal-project-focus` also compares unfocused styles and verifies the specified mint 3px focus outline and offset. These checks cover the static portal shell. Application data and JavaScript interactions need separate checks.

The optional runner requires Node.js 20+ on PATH, the Playwright package resolvable from the driver and its matching Chromium installation. An existing trusted Playwright installation can be selected by setting `AI_OFFICE_PLAYWRIGHT` to its absolute module directory. Use `AI_OFFICE_BROWSER_CHANNEL=msedge` or `chrome` for an installed branded browser. Keep the Chromium sandbox enabled. Set `AI_OFFICE_TEST_BROWSER=1` to include the real mobile regression in the unittest suite. The browser step makes zero model calls.

Use [supervised workspace dispatch](docs/orchestrator.md#supervised-workspace-run) to run a CSS edit, its browser check and the budgeted audit in one invocation.

### Independent workspace review

For a Python execution example with a required container check, see [Container execution](docs/container-execution.md).

Inspect the exact evidence locally before authorizing a model call. The packet contains the task goal, project brief, file diffs and hashes, format checks and full operator verification reports attached to the current version.

```text
python -m ai_office.workspace_review --db office.db --task TASK_ID --submission VERSION_ID packet
python -m ai_office.workspace_review --db office.db --task TASK_ID --submission VERSION_ID run --provider openrouter --model REVIEW_MODEL --allow-provider-calls
```

The second command sends that packet to the selected provider and delegates a version-specific verdict to the auditor. A grounded positive finding with a passing report sends the task to the owner. A valid rejection or a recorded failed check returns it for revision. A missing report or insufficient evidence blocks positive acceptance. If a check arrives or the version changes during inference, the finding stays in the journal as stale. The task graph links the check events to the audit request. Each evidence packet can be claimed once. A failed or interrupted request needs operator inspection. Oversize packets fail the gateway input limit before inference.

### Supervised Creative Learning Core

See [Creative Learning Core](docs/creative-learning-core.md) for owner-local historical case import, four-family production brief compilation, explicit disclosure approval, existing batch preproduction and evidence-bound native render review. Commercial sources and owner feedback must remain outside this public repository.
