# ORDO — current engineering handoff (Alpha 0.1 checkpoint)

## Start here

**For the worker testing the ORDO interface** — implement the [Knowledge Graph design prototype](#ordo-knowledge-graph) in the current test workspace. This is the scoped UI assignment for that worker and brings forward the prototype from roadmap item 6. Preserve ongoing execution tests and parallel changes. The broader execution roadmap stays in place.

Repository: p7cytrvjfd-cmd/ai-office1 (public). Active branch: feature/office-core. Last verified code commit: 3be1bde1d0099ec89f816cd295cb3921b61f2d1e (Performance Intelligence). This handoff is documentation, not a new runtime feature. Inspect the actual current HEAD, working tree, branch, existing changes and tests before editing. Do not assume a different chat or Codex worktree has pushed its work. Do not reset, force-push or merge main. Preserve other sessions' changes.

Read AGENTS.md, this file, PROGRESS.md, PROJECT_CONTEXT.md, ROADMAP.md, DECISIONS.md and relevant module docs. Historical checkpoints may describe previously untested code; later CI supersedes those specific test-status notes. Source code and actual test evidence take precedence over architecture proposals.

## Product and strategic direction
Working brand: ORDO — Orchestrated Reasoning & Digital Operations (suggested expansion, not a legally cleared name). Tagline: Intelligence, organized.
Build an autonomous cognitive organization, not a collection of chatbot personas. Owner specifies goals, constraints and approvals. Development and Design are peer offices; Media Production, R&D and independent Governance form the intended wider organization. CEOs/COOs/heads/leads/specialists are intended roles; do not claim the full workforce is implemented. CompanyOS is deterministic control and governance, not another LLM executive. Agents should be model-independent and accumulate evidence-backed experience.

Product-level competitors include Codex and Claude Code. Do not claim they lack multi-agent features, memory or skills, or that ORDO is superior without comparative evidence. ORDO's proposed differentiation is persistent organization, collective decision making, cumulative scoped knowledge, experimentally validated skills, and quality/cost-aware model routing. Measure actual product delivery, not agent count or test count. Long-term ambition: ORDO uses its own supervised workforce to develop ORDO, with isolated changes and independent acceptance.

## Verified baseline
GitHub Actions run 48186883086, job 147904169906, BUILD 015, completed successfully at code commit above.
https://github.com/p7cytrvjfd-cmd/ai-office1/actions/runs/48186883086
215 tests discovered: 210 passed, 5 skipped. Python compilation and JS syntax passed. Five performance integration tests passed, including actual SQLite control plane + dispatcher + router + worker + ledger + approval workflow + imported analytics + outcome projection, with mocked provider and synthetic media/metrics. No paid provider request or real publication in this build. Skips: FFmpeg audio/video/native MP4 (three), opt-in browser integration (one), paid live provider (one). Not evidence of actual model creativity or full commercial execution. Do not report the mock provider's simulated ledger amount as actual money spent.

Local commands from repo root: python -m unittest discover -s tests -v; python -m ai_office. Inspect existing CI and Python version requirements (workspace uses tomllib, hence Python 3.11+). Existing portal is local owner console, not hardened multi-tenant cloud SaaS. Do not assume credentials or paid quota are available.

## Implemented module map
- core.py / management.py: durable SQLite task/project state, fixed identity/authority, scoped delegation, artifact hashes, dependencies, independent auditor and owner gates, transactional events. Not full dynamic workforce.
- gateway.py / council.py / worker.py / jobs.py: provider-neutral inference, advisory CEO consultation, durable queues, specialist draft generation, dependencies and artifacts. Ordinary worker does not execute general code changes or external tools.
- budget.py / model_router.py: project inference reservation/reconciliation and explicit route policies, observed reviewed artifact statistics, exact resolved model checks. Estimates are not provider hard caps; audit older paid entry points separately.
- workspace.py / workspace_review.py / browser_checks.py: existing bounded isolated text-file changesets, owner-selected files, exact replacements and syntax checks, exports, limited browser profile. Audit these before implementing execution. Do not present this as unrestricted terminal/coding agent or a generic sandbox.
- memory.py / skills.py / experiment.py / scene_benchmark.py / experiment_runner.py: scoped evidence-linked memory, versioned skill candidates, held-out scene-contract experiments, budgeted acquisition and explicit promotion/rollback. No demonstrated autonomous learning on real software projects.
- research.py / research_scheduler.py / competency.py / hypothesis.py / learning.py: read-only GitHub metadata research, screening, bounded scheduling, competency gaps, hypothesis generation, supervised learning cycles. No automatic install/promotion/daemon.
- knowledge_graph.py / orchestrator.py: evidence-backed graph; bounded project dispatch over exact ready jobs, render, research and learning. Explicit permissions, durable claims, separate recovery; no automatic approvals or general autonomous CEO planning.
- communication.py: task-scoped owner-to-agent consultation, not agent-to-agent collaboration or streaming.
- batch.py / native_render.py / render_queue.py / reel.py / shoot.py: text preproduction, primitive scene contracts, supervised rendering and local media workflows; actual Blender/live providers not verified in latest suite. Older entry points may have different budget enforcement.
- social_intelligence.py / video_understanding.py / semantic_video.py / audio_intelligence.py: authorized analytics import, local signal measurements, optional explicit budgeted frame interpretation, energy analysis and unverified transcript import. No direct social-platform ingestion, automated ASR, verified semantic labels or universal access rights.
- viral_patterns.py / creative_intelligence.py / performance.py: source-local descriptive cohorts and hypotheses, brand brief and owner-approved paired preproduction DAG, preregistered owned-media pilots with measured feature/media hashes and fixed-age view deltas, source-bound reviewed outcomes. Single pair is descriptive, not causal proof or automatic skill promotion.
- portal.py / command_center.py / command_control.py / portal_assets/: authenticated local console, 13 Command Center sections, task evidence, graph, selected owner controls, snapshot projection. Creative/performance controls mainly CLI; no full real-time event streaming. Browser visual regression not demonstrated in latest CI.

Read relevant docs for API and database contracts. Do not duplicate existing modules simply because old ROADMAP says a milestone is open.

## NEXT: Execution Layer (highest priority)
Stop expanding speculative subsystems. Make a small real execution slice work end-to-end. The owner wants staff to create actual working websites/apps, not Markdown-only proposals. Audit current workspace/job/review/orchestration/budget/auth boundaries first. Reuse existing infrastructure.

Suggested sequence (implementation decisions to be justified, not prescribed dependencies):
1. Define a narrow typed capability contract: explicit owner-granted project workspace, approved operations, bounded inputs/outputs, exact task/job/attempt binding, audit and artifact digests. Separate untrusted model proposals from executor authority.
2. Build a real isolated execution adapter for one useful task, initially a small local web app or source patch with reproducible tests. Use a fresh isolated workspace, no writes outside it, no ambient credentials, network denied by default, bounded time/process/output/storage. Do not mistake a subprocess timeout, cwd or path validator for a security sandbox. If a suitable OS/container isolation backend is unavailable, fail closed; document the limitation rather than executing generated code on the host.
3. Produce real artifacts: changed files/diff, execution transcript with bounded redaction, exit codes, test results and checksums; browser screenshots when real browser available. Bind to the existing task approval pipeline. No model claims of execution without evidence.
4. Integrate a bounded tool step with existing orchestrator and budget controls only after the adapter works. Preserve exact job claims, failure handling, recovery, and owner/auditor approvals. No auto-merge, release, network or paid calls without explicit scope/permission.
5. Add positive and negative regression tests: path traversal/symlink escape, invalid tool/args, unauthorized project, denied network/credentials, timeout/output limits, stale snapshot, duplicate claims, failed tests blocking acceptance, cancellation/recovery as supported. Run full regression suite and report actual results. If real isolation/browser/provider is missing, explicitly distinguish skips from verified capabilities.

Acceptance for this milestone: a small actual application/patch in an isolated workspace, actual test execution with reproducible evidence, independently reviewed artifact, no unauthorized host modification, no merge/deployment. A fake executor is useful for policy tests but not sufficient to claim the real execution milestone is complete.

## Subsequent roadmap, not today's implementation scope
1. Execution Layer (current).
2. Tool Intelligence: typed tool/capability registry, vetted MCP adapters and permission/approval/usage enforcement. No automatic installation from research.
3. Collective Intelligence: structured agent-to-agent messages, independent proposals, bounded negotiation, delegations, disagreements, scoped context and governance.
4. Executive Autonomy: CEO goal decomposition, capacity-aware assignment, bounded supervised project delivery, recovery and human escalation.
5. Competitive Benchmark: ORDO vs Codex vs Claude Code on identical held-out software/design tasks, comparable budget/time/models where feasible, independent functional/security/visual scoring; track repeated projects for cumulative learning.
6. Living Architecture: actual task/event-driven motion visualization beside primary work area, not decorative animated flowcharts. Show real nodes/edges, current action and selected entity. User rejected prior generic diagram animation; visual direction remains unresolved. No invented activity. Prototype and get approval before large UI refactor. Read docs/ORDO_CREATIVE_CONTEXT.md; restrained black/graphite/silver, high-end computational minimalism, accessible reduced motion. No claims that demo represents shipped features.

## Handoff operating protocol
Use current Git status and review existing work first. Work in coherent vertical slices with actual tests; avoid empty scaffolding or rewriting sound subsystems. Update PROGRESS.md and DECISIONS.md with precise implementation and verification. Report commit/branch, passed/failed/skipped tests, real execution evidence, limitations and next action. Keep repository public-safe; never include conversation transcripts, personal data, secrets, private assets or sensitive logs. Ask owner before paid provider use, real external publication, deployment, permission changes or main merge. Do not request API tokens in chat or commit them. Preserve human approval gates. When continuing in a separate session, read this handoff and inspect latest repository state instead of assuming shared chat history.

<a id="ordo-knowledge-graph"></a>

## ORDO Knowledge Graph — задание для тестового интерфейса

**Собери работающий интерактивный прототип в существующем Command Center.** Приоритет этого задания — дизайн графа и его поведение во время теста. Сохрани доступ к текущему представлению. Покажи результат до масштабной переделки кабинета. Остальные направления разработки продолжаются независимо.

### Что должен увидеть владелец

Открываю запущенный тест. Рядом с задачей виден фрагмент сети проекта. Выбираю исполнителя и вижу, с какими задачами и знаниями он связан. Изменение в очередном снимке проявляется там, где оно произошло. Разворачиваю этот же фрагмент на весь экран, отъезжаю камерой и понимаю его место в общей структуре. Возвращаюсь к задаче без потери выбранного узла и масштаба.

Главная проверка — могу ли я за несколько действий ответить на вопросы «Где сейчас идёт работа?», «Что изменилось после проверки?» и «Из каких записей появилось это знание?». Когда сведений нет, это должно быть видно.

### Арт-дирекция и композиция

- **Масштаб.** На десктопе карта занимает основную часть окна. Узкая навигация слева, сверху поиск и путь до выбранного объекта, справа раскрываемый инспектор. В компактном режиме рядом с основной задачей оставь её ближайшее окружение и кнопку раскрытия. На телефоне детали выезжают снизу и сохраняют видимый фокус.
- **Силуэт.** На общем плане должны читаться большие плотные области, отдельные спутники, свободные промежутки и тонкие пучки связей между ними. Геометрия следует распределению данных. Избегай одинаковых карточек в колонках, симметричного колеса из восьми иконок, случайной россыпи точек и сплошного белого клубка. Маленький проект остаётся маленьким.
- **Глубина.** Матовый фон `#050505`, панели `#111214`, вспомогательные линии `#2A2D31`, серебро `#C9CDD2`, текст `#F3F4F6`. Дальний слой различим по плотности и слабому контрасту, ближайшие связи резкие, выбранный маршрут самый светлый. Состояние дублируй формой и текстом. Подписи горизонтальные, у них есть приоритеты и защита от наложений. Без неонового свечения, декоративных шкал и вечного вращения.
- **Управление вниманием.** В начале виден силуэт сети. При наведении или фокусе проявляется одна ветвь. По нажатию существующий узел остаётся зрительным якорем, соседние связи расходятся, подпись раскрывается в детали. Остальная геометрия остаётся узнаваемой. В качестве отправной точки попробуй 140–180 мс для подсветки и 420–600 мс для смены масштаба с мягким торможением. Подстрой по записи. Движение прерывается вводом пользователя. При reduced motion меняй состояние без перелётов.

### Одна сеть на трёх масштабах

1. **Проект.** Учитывай все узлы и связи из снимка. Группируй по связности и смыслу данных, подписывай крупные группы и количество объектов. Пучок между группами раскрывается в реальные связи. Агрегаты обозначай явно. Тепловая карта по желанию показывает выбранную измеримую величину, например число связей. Укажи единицы и легенду.
2. **Задача или сотрудник.** Приближение раскрывает окружение на один или два перехода. Дай перемещение, масштабирование к курсору, жесты, фильтры по типу и состоянию, поиск по всему снимку, «Вписать», «Назад». Поиск ведёт к результату в его окружении. Остальные ветви сохраняют ориентацию.
3. **Запись и доказательства.** Покажи тип, название, статус при наличии, входящие и исходящие отношения с направлением, таблицей и ключом источника. Пример маршрута проверки — от записи памяти по `derived_from` к наблюдению, затем по `observed_version` к версии артефакта или по `observed_task` к задаче. На каждом шаге можно вернуться. Показывай только существующие связи. Различай гипотезу, память, версию навыка и результат испытания.

### Движение во время теста

Сравнивай два последовательных снимка одного проекта по стабильным ID и ключам связей. При появлении версии у задачи прояви локальную связь и сам узел. Когда приходит наблюдение, выдели его путь к проверенной версии. Если появилась запись памяти, присоедини её к источнику. Это отдельные события, порядок и наличие определяют данные. При пакетном обновлении без временных меток покажи группу изменений вместе. Отказ не равен обучению.

Не сдвигай камеру во время чтения. Сохраняй выбранный ID, запрос, фильтры и расположение неизменённых узлов между обновлениями. Предложи переход к изменению за пределами экрана. При смене проекта очисти предыдущие данные. Если текущий источник обновляется вручную, покажи время снимка и кнопку обновления. В покое сеть спокойна. События тестовой фикстуры помечай «Демо». Никаких имитаций работы агентов.

### Точки интеграции

- Проверь текущую рабочую копию и изменения других сессий. Базовый экран — `/command`, файлы `ai_office/portal_assets/command.{html,js,css}`. В изученной версии `graph(s)` выводит `matched.slice(0,100)` в колонках, инспектор тоже ограничен первыми 100 связями, а `refresh()` очищает выбор. Устрани эти ограничения в прототипе. Для длинных списков подойдут страницы или виртуализация.
- Используй `s.knowledge` из `GET /api/command/PROJECT_ID`. Сверь контракт с `ai_office/knowledge_graph.py`, `docs/knowledge-graph.md` и `docs/command-center.md`. Предел текущей проекции — 3 000 узлов и 12 000 связей. При превышении покажи ошибку отдельно от пустого состояния. Не увеличивай лимиты ради демонстрации.
- Выбери рендерер по замерам. Для плотного слоя рассмотри Canvas с доступными элементами управления и текстовым списком. Сохрани навигацию с клавиатуры, видимый фокус, доступ к каждой связи, границы проекта и полномочия владельца. Просмотр не запускает задания, модели или платные операции.
- Прочитай [визуальную основу](ORDO_CREATIVE_CONTEXT.md) и [разбор движения](https://github.com/p7cytrvjfd-cmd/ai-office1/blob/beade6dfccb94e0ebd28866a91577945a37d404a/docs/ORDO_REFERENCE_ANALYSIS.md). Применяй сохранение объекта, непрерывность пространства и постепенное появление сложности в ответ на действие.

### Что предъявить после теста

- [ ] Рабочий маршрут в кабинете и способ включить прототип. Три кадра одного проекта — обзор, раскрытый кластер и конкретная запись с источником. Отдельно покажи компактный режим рядом с задачей.
- [ ] Запись экрана 15–25 секунд без монтажных склеек. Покажи обновление, локальное изменение, раскрытие на весь экран, переход к доказательству и возврат. Для демонстрации используй обезличенную тестовую базу. Не публикуй приватные материалы, ссылки с полномочиями владельца или реальные названия задач.
- [ ] Проверь маленький граф, узел за первой сотней, более 100 соседей одного узла, плотный набор до 3 000 / 12 000, пустой ответ, ошибку и смену проекта. Сверь счётчики, измерь время первого отображения и плавность при перемещении, укажи браузер и устройство.
- [ ] Проверь десктоп 1440×900 и мобильный экран 390×844, клавиатуру и reduced motion. Запусти регрессионные тесты проекта. Отдельно перечисли выполненные проверки, пропуски и ограничения. Если запись или браузер недоступны, укажи это в отчёте.
