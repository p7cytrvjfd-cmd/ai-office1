# Progress — handoff baseline

Repository: p7cytrvjfd-cmd/ai-office1. Development branch: feature/office-core.
Baseline source commit inspected via GitHub tree: 7912d37695c573a7cb92aeef64289fa71212d829.

## Implemented in baseline
- ai_office/core.py: five static employee identities, SQLite task persistence, transactional event records, assignment authorization, task lifecycle and auditor/owner approval.
- ai_office/__main__.py: illustrative demonstration, not real AI.
- tests/test_core.py: five unit test methods covering approvals, rejection/resubmission, cross-office assignment, invalid actor/evidence and persistence.
- docs/architecture.md and README.md: initial architecture and local commands.

## Verification
GitHub branch and file tree confirmed. The baseline's five tests were written but execution was not confirmed in the planning chat. Run them now; do not inherit earlier test-pass claims about a different local prototype. No live LLM request, real coding agent execution, browser test or dashboard has been verified.

## Not implemented
LLM Gateway, actual agent runtime, CEO negotiation, authenticated API, budgets, scheduler, advanced memory, world model, independent model-based auditing, sandboxed execution, research, evolution and dashboard. Current evidence field is only a string reference; it does not verify an artifact. Actor IDs are trusted internal parameters, not authentication.

## Next action
Run baseline tests and audit the code, then implement LLM Gateway as specified in AGENTS.md and ROADMAP.md. Record actual commands, outcomes, changed files and remaining blockers here after each milestone.

## Verified gateway and first CEO runtime slice

Audited branch head 1e47cb4. Assignment and task transitions authorize the actor before mutation and write their events in the same SQLite transaction. Revisions require specialist resubmission. The auditor is independent by trusted actor ID, and the owner can approve only an audited task. Authentication, evidence verification and external audit-log integrity remain open.

Baseline: all five existing tests passed on Python 3.12 after allowing access to the Windows temporary database directory. The original sandbox run failed on directory permissions. The default module entry point ran and produced the illustrative rejection and revision.

Implemented ai_office/gateway.py, ai_office/council.py and tests/test_cognition.py. Ran python -m unittest discover -s tests -v: 13 passed, one opt-in live provider test skipped. Tested the HTTP contract at the transport boundary, bounded retries, invalid positions and token accounting, isolated first positions, identical review context, escalation, idempotent completion, interruption and preservation of task gates. Ran python -m ai_office and python -m ai_office.council --help.

Live inference and proposal quality await an explicitly funded provider run. No verified autonomous implementation by engineers or designers. Further work includes model-based independent review, durable monetary reservations, operator reconciliation of uncertain requests and evidence validation before execution.

## Evidence and independent audit checkpoint

Implemented optional mandatory artifact submission, version-scoped access and review, digest checks at acceptance and owner approval, and a one-request advisory text audit. Prior reference-based tasks remain compatible. New submissions can promote a legacy task to require stored evidence for later revisions.

Verified on Python 3.12 with python -m unittest discover -s tests -v: 21 passed, one opt-in provider test skipped. New regressions cover legacy schema reopen, stale reviews, scope, corruption, atomic rollback, false quotations, malformed input and advisory-only operation. The demo and audit CLI help ran successfully. Captured an actual suite run, submitted its 2518-byte output and retrieved identical bytes as the auditor (SHA-256 10cbc0e5e4578771463b7cb4d56c975ecd8c66bd05e3c904818b567927c3b704). Model behavior remains unvalidated on a live provider. Evidence storage has a per-artifact limit and no project-wide storage quota yet.

## Local owner portal

The organization view shows registered identities and real task assignments. A separate static graph documents implemented modules. Task graphs project one SQLite read snapshot, including saved proposals and replies, versions, advisory findings and lifecycle events. New tasks require managed evidence. The interface downloads verified bytes and exposes owner approval only at the awaiting_owner gate. The HTTP service checks the gate independently.

Verification: 24 tests passed, one opt-in provider test skipped. python -m ai_office ran. Headless Edge exercised a 1440x900 desktop viewport and 390x844 mobile viewport on an isolated database. Verified navigation, graph search, task creation, exact downloaded bytes, owner acceptance after a fixture auditor verdict and no horizontal mobile overflow. No live inference or deployment. Current graph rendering loads each selected graph into memory; very large ledgers have not been benchmarked.

## Decision grounding and evaluation

Added optional frozen decision briefs to the real council path and a paired feasibility benchmark for two deployment conditions. Portal task graphs expose each decision's cited fact, alternative, tradeoff, proposed experiment and failure condition. Verified with python -m unittest discover -s tests -v (27 passed, one live test skipped), python -m ai_office, python -m ai_office.evaluate cases, and the existing Edge smoke flow. A constant test-provider choice failed the paired criterion for both roles. This is a regression test of the evaluator. No live CEO score, measured quality gain, professional learning or completed experiment is claimed.

## Intelligence Library and second provider

Added 35 candidate repositories covering all eight submitted topics, the original top 15, portal search and experiment notes. New brief-enabled meetings freeze an original role-scoped practice for each CEO. Added explicit OpenRouter routing to council, audit and paired evaluations. 29 tests passed and the opt-in OpenAI live test was skipped. Edge verified library counts, top 15 and GEPA lookup, plus the owner workflow at desktop and mobile widths. The default module ran successfully.

Live OpenRouter authentication succeeded. A free Liquid model returned the expected digit on a short standalone request (33 input and 57 output tokens). Four free-model paired evaluation attempts stopped at the first turn due to throttling or an incomplete response/usage. No completed CEO assessment or quality gain was observed.

## Live paired evaluation, 2026-12-08

Both peer CEOs completed the two public field-inspection cases through OpenRouter. Development used GPT-4.1 and Design used Claude Sonnet 4.6. All four independent initial positions selected the feasible option and cited the deciding deployment fact. Both meetings escalated during peer review. The offline UI needed an explicit pending-sync label, and slow server acknowledgement on a shared terminal left a duplicate-submission risk. These are proposed tests and identified risks; no user study was performed.

The final run used constrained JSON generation and concise text fields. Earlier attempts produced an invalid position and a truncated review. OpenRouter reported USD 0.088853 across all 14 calls including those attempts. The experiment runner enforced a separate USD 0.50 aggregate limit and price ceilings. The standard evaluation CLI does not impose that monetary limit. The narrow public pair measures adaptation to these constraints only. Regression suite: 29 passed, one opt-in live test skipped; default demo executed.
CEO Academy checkpoint: ran real GEPA 0.1.4 with GPT-4.1 mini on the development practice. Eight calls cost USD 0.0034568. Baseline held-out scores were 1 and 0.5; challenger scores were 0 and 0 due to invalid decision records. GEPA retained the seed and the challenger was ineligible. Added code-level role context adaptations from Superpowers and Anthropic webapp-testing, including pinned revisions and license notices.

- Added a bounded footage editor and visual review through OpenRouter. Live trial on a client-supplied clip produced a reshoot recommendation confirmed by the separate visual reviewer. Two requests reported a combined USD 0.003466. The live trial produced a shot plan and review evidence; a separate FFmpeg smoke run validated the render and decoding path. 33 local tests passed and one opt-in test was skipped.

- Shot planning and local footage intake are implemented. Tests cover submission binding, replay, rejection of invalid shot fields and phone rotation metadata. The two live text requests reached the recorded limit. One timed out, and the other returned a plan that failed local validation. No live shot list was approved.

- Connected the registered portrait take to a returned Reel submission. The editor verifies the local snapshot against the intake digest and records the prior version and source digest. Verified end to end using real FFmpeg on an existing video and fixture model responses. Verified decoding and evidence hashes on the new submission. No real reshoot or approved final reel was available. 36 tests passed, one opt-in test skipped.
- Added project grouping and a durable execution queue for engineering and design drafts. Added enqueue, cancellation and progress in the owner portal, role-scoped project context, versioned draft submissions, revision handling and cost metadata. 39 tests passed, one opt-in test skipped. Worker regression checks use fixture model replies and no live provider charges.
Browser smoke test in Edge covered project creation, project selection in the task form, enqueue, cancellation, artifact download and approval after an independent fixture verdict.
- Workspace pilot: GPT-4.1 produced a focused CSS change to the portal project selector in one OpenRouter request (USD 0.008686). The checked-out CSS was unchanged. Edge compared the exact artifact with the baseline at 1440 and 390 pixels and confirmed a 3-pixel outline and offset plus an unchanged unfocused control. The check was recorded in the pilot database. 41 offline tests passed, one opt-in provider test skipped. No general-purpose generated-code runner is included.
- Independent workspace review now binds a model verdict to one diff and its verification reports, records cost and provenance, exposes the review in the task graph, and passes rejection feedback to the specialist. The offline packet command read the existing portal CSS pilot and its Edge desktop/mobile report. Ran python -m ai_office and the full unittest suite (48 passed, one opt-in live test skipped). Model decisions in this checkpoint used fixture replies. A live workspace audit and integrated test execution are pending.
- Integrated two local browser verification profiles into the workspace worker, audit packet and task graph. The existing CSS pilot passed the automated keyboard check in Edge at 1440px and 390px. The runner measured a 2px baseline and a 3px candidate focus outline and offset. A separate seeded mobile-only regression failed at 390px, passed the desktop assertions and blocked acceptance. Its specialist and advisory replies were fixtures. Ran python -m ai_office and the full unittest suite with AI_OFFICE_TEST_BROWSER=1 (52 passed, one paid provider test skipped). Browser runtime tested with Playwright 1.62.1 and Edge 158. Static shell checks do not exercise the portal JavaScript or dynamic task data.

## Production dependency slice
Added owner-authorized same-project task dependencies, cycle rejection, start-time prerequisite integrity checks, queue skipping for blocked jobs, and versioned text artifact handoff into specialist inference. Added four regression tests. Tests were authored but not executed in this connector session; the existing 52-pass report applies only to the previous checkpoint. No new live provider calls, Blender execution, or batch UI. See docs/production-pipeline.md.

## ORDO batch preproduction checkpoint
Added atomic, idempotent creation of up to 100 independent concept/script/storyboard chains using existing specialist roles, artifact requirements and job queue. Added readout CLI and five regression tests. Refactored task creation, dependency creation and enqueue into transaction-internal helpers while retaining public transaction wrappers. Added public-safe creative baseline (not the media archive). New and prior pipeline tests are not executed in this session because container DNS cannot reach GitHub. No model calls or rendering performed. No automatic approvals, budget reservations, dedicated media staff or portal controls yet.

## Native render pilot
Added bounded JSON scene validation, fixed Blender 4.x script, explicit local CLI, example scene, and FFprobe output contract. Four isolated tests passed in the local development copy (including a real FFmpeg fixture); Python compilation passed. Blender unavailable; actual 3D render unverified. Entire repository regression suite not executed. No model calls, paid rendering, automatic batch stage, external artifact store or sandbox integration. See docs/native-render.md.

## Supervised Render Manager checkpoint
Added ai_office/render_queue.py, CLI and five regression tests. Owner-approved scene submissions are bound to durable jobs; claims fence stale workers, one render runs per database, video payloads have bounded storage and digest checks, and video review and owner approval are separate from scene approval. Tests are authored, not executed in this connector session. Container cannot resolve GitHub; Blender unavailable. No live provider calls or production render. Batch generation of structured scenes and portal integration remain pending. See docs/render-queue.md.

## Batch-to-render bridge
Added optional scene tasks per existing preproduction item, strict JSON generation/validation in specialist worker, and owner-authorized enqueue of approved batch scenes into the render queue. Three regression tests authored for the extension, fixture-model structured handoff and invalid output rejection. Not executed in connector session; no live LLM or Blender run. This is a one-shot primitive preview per item, not a full video production system. Existing three-stage batches remain unchanged until extended.

## Budget Controller checkpoint
Added persistent project budget policies, active-job-bound reservations, cost settlement, uncertain-charge blocking, owner reconciliation, status CLI and eight regression tests. Specialist worker CLI now uses the ledger by default and denies provider calls without a configured project budget. No live provider calls. Full suite and new regressions not executed in this connector session (container cannot resolve GitHub). Other paid entry points are not yet covered; no hard provider-account spending guarantee. See docs/budget.md.

## Management Engine checkpoint
Added opt-in project delegation, fixed CEO/COO/Head/Lead profiles for development and design, direct-report grants, ancestor task quotas and revocation, atomic managed assignment/enqueue, CLI status and management audit events. CompanyOS checks managed authority; existing legacy CEO rules remain outside managed projects. Overview exposes grant data and task graphs distinguish manager actors. Seven regression tests authored, not executed in connector session: local git ls-remote fails DNS resolution. No new runtime employees, manager inference, Media Production hierarchy, UI controls or paid calls. See docs/management.md.

## Cognitive Core / persistent memory checkpoint
Added evidence-linked observations on managed task rejection and owner approval, idempotent historical collection, project-and-specialist-scoped memory candidates, explicit owner promotion and retirement, version replacement, bounded lexical retrieval and frozen specialist-job context. Seven regression tests authored. No automatic lesson generation, cross-project sharing, benchmark-backed improvement or model training. Tests not executed in this connector session; no paid calls. See docs/cognitive-core.md.

## Skill Registry / supervised evolution checkpoint
Added project-and-specialist-scoped skill baselines, evidence-linked challengers, immutable paired holdout plans, report validation and eligibility policy, owner promotion, rollback with generation fencing, active skill retrieval and per-job snapshots. Six regression tests authored. No actual external benchmark measurements, paid calls or model training. GitHub is reachable via connector, but local git ls-remote fails DNS; new tests and full suite not run. See docs/skill-evolution.md.

## Experiment Laboratory checkpoint
Added scene-contract offline paired evaluator, atomic experiment submission, stored raw evidence and reproduction at native-protocol report registration/promotion. Four isolated evaluator tests passed against copied dependency functions; two integration tests authored, not executed. Full repository clone remains DNS-blocked. Fixture outcomes are not model performance evidence. No paid calls, actual model experiment or Blender render. See docs/experiment-lab.md.

## Research Intelligence checkpoint
Added public fixed-host GitHub discovery/pinning client, immutable project-scoped snapshots, auditor screening and atomic research hypothesis-to-skill-candidate linkage. Three example snapshots obtained from actual GitHub connector metadata/commit reads (Inspect AI, Graphiti, GEPA); no external code installed. Five regression tests authored, not executed. Local clone still DNS-blocked; runtime network client not exercised live. No autonomous research, paper scout, automated license/security assessment or paid calls. See docs/research-engine.md.

## Knowledge Graph checkpoint
Added read-only typed project graph with source-backed relationships, evidence integrity indicators, bounded neighborhood queries, CLI and authenticated local owner portal JSON endpoint. Four regression tests authored, not executed. No new graph database, model calls, inferred links or visualization screen. Full repository tests remain pending. See docs/knowledge-graph.md.

## Research Scheduler checkpoint
Added disabled-by-default per-project scheduling policies, conservative global production admission checks, daily UTC tick quotas and cooldowns, offline investigation/screening inbox, optional bounded public GitHub discovery, durable single running tick with manual recovery, and finite foreground loop. Seven regression tests authored, not executed. No installed daemon, scheduled service, live scheduler network calls, LLM calls or automatic promotion. See docs/research-scheduler.md.

## Competency Engine checkpoint
Added owner-configured skill/protocol targets, current-version evidence assessment with report reproduction where supported, unknown/critical/gap/met states, deduplicated targeted research leads, CLI and authenticated local portal endpoint. Five regression tests authored, not executed. No general intelligence scores, CEO profile aggregation, actual training, model provenance or paid calls. See docs/competency-engine.md.

## Hypothesis Generator checkpoint
Added bounded model-assisted practice proposals from scoped failure leads, preview and frozen request provenance, shared project budget reservation, one attempt per lead, explicit conversion to inactive skill candidate, rejection and recovery. Seven tests authored, not run. No real inference, automatic competency-gap routing, separate research budget or paid experiment acquisition. See docs/hypothesis-engine.md.

## Paired experiment acquisition checkpoint
Added owner-authorized scene response acquisition, durable per-call evidence and shared project/trial reservation checks, stopped-run fencing, no replay, automatic report submission and acquisition verification at promotion. Six fixture integration tests authored. Prior GitHub Actions run 48170650371: 136 discovered, 133 passed, 3 skipped. No paid inference in this iteration. See docs/experiment-runner.md.

## Model Router checkpoint
Added scoped owner route allowlists and thresholds, reviewed budgeted artifact statistics, deterministic quality/cost ranking, explicit unproven bootstrap, exact-job claim guard with frozen decision, resolved-model check and CLI. Six integration tests authored. Previous acquisition CI 48171449913: 142 discovered, 139 passed, 3 skipped. No live model calls in this iteration; observational scores are not model benchmarks. See docs/model-router.md.

## Continuous Learning Runtime checkpoint
Added durable failure-lead-to-promotion learning cycles for engineering scene skills, immutable enrollment, one-stage ticks, explicit paid and owner decisions, report registration, pause/resume, terminal/stale detection and authenticated portal overview. Six integration tests authored. Previous router CI 48172314023: 148 discovered, 145 passed, 3 skipped. No live provider calls or daemon. See docs/continuous-learning.md.

## Autonomous Orchestrator checkpoint
Added project-scoped read-only dispatch planning, bounded run, exact specialist/render claim, production priority, learning/scheduler integration, explicit side-effect flags, durable step history and recovery, authenticated portal endpoint. Seven tests authored. Prior learning CI 48173232001: 154 discovered, 151 passed, 3 skipped. No live provider or rendering calls in development. See docs/orchestrator.md.

## Command Center checkpoint
Added monochrome read-only owner dashboard connected to project database snapshot, six sections, interactive knowledge graph and provenance, ledger/queue/dispatch/learning/competency/research/model statistics. Preserved legacy task actions. Three tests authored and JS syntax check added. Previous orchestrator CI 48174770217: 161 discovered, 158 passed, 3 skipped. No paid calls. Browser visual validation remains separate. See docs/command-center.md.

## Interactive controls checkpoint
Added scoped owner local budget/research/cycle controls, verified proposal/report previews, atomic optimistic revision fencing, same-origin session checks and explicit confirmations. Six tests authored. Previous CI 48175966474: 164 discovered, 161 passed, 3 skipped. No paid calls; CLI remains execution path. No chat/live push/model route editor yet.

## Communication checkpoint
Added task-scoped durable owner consultations, bounded role context, project budget integration, CLI preview/reply/recovery, Command Center message queue/history. Four fixture tests authored; CI separate. Media Intelligence architecture documented, no platform collectors yet. Prior CI 48176635869: 170 discovered, 167 passed, 3 skipped.

## Social Intelligence checkpoint
Added authorized export source registry, immutable observation/batch digests, atomic deduplicated import, source-local view growth, explicit unranked states, expiry/revoke/purge and Command Center media telemetry. Six tests authored. Prior communication CI 48177575543: 174 discovered, 171 passed, 3 skipped. No external social access, actual content analysis or paid calls. See docs/social-intelligence.md.

## Video Understanding checkpoint
Added bounded local MP4 signal measurement, visual candidate transition/brightness timeline, audio RMS, separate media authorization, source/item-bound evidence and expiry cascade, Command Center section 09. Six tests authored including real FFmpeg synthetic video, CI media dependency step. Prior CI 48178841198: 180 discovered, 177 passed, 3 skipped. No paid calls or semantic model analysis. See docs/video-understanding.md.

## Semantic Video checkpoint
Added same-media verified frame sampling, explicit external disclosure and provider gates, budgeted single semantic call with durable evidence, schema-checked frame-linked descriptions/hypotheses, lifecycle cascade and portal display. Six tests authored; no paid calls. Prior build 010 media installation was still running at checkpoint; CI returns to offline dependency check rather than installing unbounded packages. See docs/semantic-video.md.

## Audio & Speech checkpoint
Added 100 ms audio energy timeline, quiet runs and energy-rise candidates, matching media hash local decoding, timestamped transcript import with permission and unverified origin, lifecycle cascade and dashboard. Six tests authored (one optional real media test). Prior CI 48180834799: 192 discovered, 188 passed, 4 skipped. No speech-to-text model or paid calls. See docs/audio-intelligence.md.

## Viral Pattern Engine checkpoint
Added source-local full measured cohort comparisons, age/interval bands, duplicate and stale evidence exclusion, four fixed video/audio features, minimum known sample counts, median differences and unvalidated original-content test proposals. Command Center 11 exposes evidence rows and hashes. Six fixture tests authored. Prior CI 48182143755: 198 discovered, 193 passed, 5 skipped. No causal inference, real social data, paid calls or persisted frozen pattern studies yet. See docs/viral-patterns.md.

## Creative Intelligence checkpoint
Added explicit brand brief, frozen aggregate research plan with cohort hash, exact owner approval and revalidation, atomic five-task original paired preproduction DAG, lifecycle purge and Command Center 12. Six fixture tests authored. Prior CI 48183638851: 204 discovered, 199 passed, 5 skipped. No paid calls, actual creative outputs, render, publication or performance evaluation yet. See docs/creative-intelligence.md.

## Performance Intelligence checkpoint
Added preregistered owned-media paired pilot, exact approved artifact and media binding, measured arm validation, fixed-age view outcomes, separate auditor review, source lifecycle and Command Center 13. Five integration tests authored including full fixture dispatch-to-reviewed-outcome flow. Prior CI 48184407786: 210 discovered, 205 passed, 5 skipped. No live inference, final video production or publication. See docs/performance.md.

## Verified Alpha 0.1 checkpoint and next handoff
GitHub Actions 48186883086 (job 147904169906), code commit 3be1bde1d0099ec89f816cd295cb3921b61f2d1e: 215 tests discovered, 210 passed, 5 skipped, Python compile and JS syntax successful. All five performance tests passed, including fixture-based integrated routing/dispatch/worker/budget/approval/measurement workflow. Skips: three FFmpeg media tests, opt-in browser test, opt-in paid provider test. No actual external publication or live paid provider in this build. New priority: real bounded Execution Layer using existing workspace and review infrastructure. See docs/CODEX_HANDOFF.md for current engineering context. Handoff update is docs only.

## Execution Layer — workspace admission
Audited Alpha 0.1 at 6ea0284. The first Windows run exposed a ledger test teardown failure (open database handles). Corrected cleanup order. Added workspace CLI preview and exact owner-authorized job claims, approved dependency handoff, project ledger reservation and resolved-model checks. Six regressions cover scope mismatch, restart, duplicate calls, billing and model drift. The dispatcher still excludes workspace jobs.

Local validation: python -m unittest discover -s tests -v with AI_OFFICE_TEST_BROWSER=1 and paid tests disabled: 221 discovered, 217 passed, four skipped (three FFmpeg, one live provider). Edge ran the mobile CSS regression. Python compilation, portal JS syntax and python -m ai_office passed. Inference and billing tests used fixtures. Docker, Podman and an installed WSL environment were unavailable. No general generated-code execution, live model calls or deployment in this checkpoint.

## Execution Layer — first real container check
Docker Desktop 4.102.0 with Linux Engine 29.10.1 ran the pinned Python image. The fixed project-summary program passed three real container cases, including assertions on UID, interfaces and credential absence. The version with incorrect blocked counts failed and Company OS rejected a positive verdict. The fixture source was supplied by the test. The exact artifact and generated evidence passed through the existing review and owner acceptance interfaces. The container check is local and explicit.

Ran python -m unittest discover -s tests -v with AI_OFFICE_TEST_DOCKER=1 and AI_OFFICE_TEST_BROWSER=1. 223 discovered, 219 passed, four skipped (three FFmpeg, one paid provider). Python compilation and python -m ai_office passed. No paid calls or production deployment. General application builds and dispatcher integration are pending.

## Execution Layer — live workspace pilot
Ran a synthetic project-summary task with GPT-4.1 Mini through the budgeted workspace path. The model replaced the constant blocked count with an exact status count. The candidate passed all three Docker cases. A separate run of the original source failed the mixed-status case. The first GPT-4.1 audit response failed local validation. After the operator recorded the measured baseline comparison, the auditor cited that comparison and accepted the candidate for owner sign-off. Both reviews and the container report refer to the same submitted file version. The task reached awaiting_owner.

OpenRouter reported USD 0.0064636 in total for one engineer request and two audit requests, including the rejected response. The pilot used synthetic input. The audit retry and transfer between stages were initiated by the operator.

## Execution Layer — supervised workspace dispatch
Added a workspace-run command that advances an explicitly approved Python job through edit, container check and budgeted audit. Saved stages are reused on restart. When a check fails, Company OS returns the exact version to the specialist with the failed case. Project task lists now show unapproved prerequisites.

Ran the full suite with Docker and Edge enabled. 227 discovered, 223 passed, four skipped (three FFmpeg and one paid model test). The workspace dispatch integration used real Docker and fixture responses for the two models. A separate Edge run verified that the real portal displays and clears a blocking prerequisite after owner approval. Python demo and JavaScript syntax checks passed. No paid requests in this checkpoint.

## Execution Layer — browser verification in the dispatcher
The dispatcher now runs either portal CSS profile as a separate authorized stage and records the measured result under the submitted version. A passing report includes a literal summary for the auditor. A failed check returns the task with the viewport and failed condition.

The real Edge regression exercised desktop and mobile widths, continuation after edit, owner review for the working CSS and revision for a mobile-only regression. Both models used test responses. The full Docker and Edge suite ran 228 tests. 224 passed and four were skipped (three FFmpeg and one paid provider). JavaScript syntax and workspace-run help passed. No paid requests were made.

## Incomplete provider replies
A live creative pilot exposed that incomplete provider replies were discarded together with the available termination reason and reported charge. The gateway now retains only diagnostic and billing metadata. The ledger settles a reported charge and otherwise retains the reservation. Partial creative output never becomes a submitted artifact. The offline suite ran 230 tests. 222 passed and eight opt-in tests were skipped.

## Dispatcher media concept review
The existing dispatcher can now budget and invoke a distinct auditor for a batch concept and queue one revision with the grounded finding. The saved live pilot reached owner review through the dispatcher. Its first free-form citation failed validation. The replacement contract selected an exact source line. The live auditor accepted the concept despite its generic line-and-node reveal. That outcome demonstrates the handoff but exposes weak creative judgment. No downstream script, storyboard or render ran. The ledger recorded USD 0.009197 across the concept and both audit attempts.

The offline regression suite ran 234 tests. 226 passed and eight were skipped. The focused tests verified the revision handoff and retry bound, the owner gate, budget denial and invalid evidence protection.

## Creative Learning Core — supervised integration
Added the local project-scoped historical case import, separate owner-only reference, deterministic four-family creative compiler with immutable plan digest and explicit disclosure approval, existing BatchProduction enqueue, and structured auditor gate for compiled native renders. Existing Memory and SkillRegistry remain the authorities for evidence-linked lessons and tested skill evolution. Private imports are not attached to queued plans, and historical owner feedback is not promotion evidence.

Local verification against the motion-pilot snapshot: baseline 238 discovered, 233 passed, five skipped; integrated suite 243 discovered, 238 passed, five skipped (two Docker, two browser, one paid provider). Five new integration tests cover private project isolation, plan identity/disclosure, domain selection, scoring, and the existing independent render/owner gates using synthetic fixtures. Python demo, compilation and portal JavaScript syntax checks passed. A separate private local smoke import verified the original supplied seed without placing any client data in source. No actual film, paid calls, model-weight training, autonomous skill improvement or automated visual interpretation were demonstrated. See docs/creative-learning-core.md.
