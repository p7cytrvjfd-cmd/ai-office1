# Implementation roadmap

Work by vertical slices. A milestone is complete only when its acceptance tests and evidence exist. Update status from actual execution.

## 1 — Company Core (partial)
Existing: SQLite task lifecycle, static identities, events, auditor and owner gates.
Next: run baseline tests; improve typed contracts and state transitions, resource cleanup, concurrency boundaries, cancellation/retry/recovery, project grouping, budgets and approval scopes as required. Add provider-neutral LLM Gateway (real adapter, explicit configuration, timeouts, bounded retry, usage metadata, deterministic mock tests and opt-in live test); no secrets or implicit paid requests. Add authenticated API only once identity boundaries are designed.
Exit: reproducible local run, persisted state, unauthorized transitions rejected, failures recorded, budget enforcement tested, real provider request demonstrated separately when credentials authorized.

## 2 — First Cognitive Organization
Five employees, role-specific context and model routing; independent CEO proposals, typed messages, objections, revisions, bounded arbitration and evidence-backed acceptance. Auditor cannot be bypassed. First end-to-end project workflow with real LLM and observable events.
Exit: independent positions are persisted before sharing; disagreement and retry limits tested; no simulated output described as real work.

## 3 — Real Execution
Scoped GitHub tools, isolated coding workspaces, artifact storage, terminal and browser tools; reproducible tests and visual QA. Explicit tool policy and approvals, dependency review and rollback.
Exit: small real app built in isolated branch, tests executed, screenshots and evidence attached, denied actions and cancellation tested, owner review required before merge/release.

## 4 — Cognitive System
Versioned multi-level memory, contextual retrieval, world model, owner preference feedback, failure memory, decision and evidence records, quality/competency evaluations. Begin simple relational storage; add embeddings only when measured benefit.
Exit: retrieval and isolation tests, preference corrections/rollback, evidence validation and regression benchmark.

## 5 — Research & Evolution
Research scouts, source attribution, safety/license review, experiment queue, baseline comparisons and owner-approved self-improvement.
Exit: real research report and isolated experiment with measured comparison and rollback.

## 6 — Dashboard
Develop internal command center with organization, live events, projects, decisions, approvals, research, memory explorer, agent lab, model arena and replay. Use actual backend events and metrics; responsive and accessible design, browser-based verification.
Exit: working UI against real service; automated functional and visual checks, design and independent audit.

## 7 — Full Company
Dynamic staffing, parallel projects, scheduling and bounded proactive autonomy; stronger persistence and operations as justified. Validate resource limits, failure recovery, cross-project isolation and comparative quality before claiming production readiness.

## Implementation checkpoint

The gateway and the first CEO consultation are implemented and tested offline. Live provider evidence, end-to-end execution, monetary budgets and authenticated identities remain open for milestones 1 and 2. See PROGRESS.md for the verification record.

Evidence checkpoint: optional versioned SQLite artifacts, integrity checks and independent advisory text review are implemented. External execution provenance, evidence quality evaluation on real tasks, project quotas and live provider evaluation remain open.

Dashboard checkpoint: a loopback owner console exposes the organization graph, source architecture map and task evidence/decision graphs, with local owner actions. Production hosting, multi-user identity, execution tooling and live model evaluation remain future milestones.
The research registry, role-scoped initial practices and Design CEO pilot sequence are described in [Intelligence Library](docs/intelligence-library.md).
Execution checkpoint: persistent projects and specialist queues are available in the owner portal. Text drafts travel through the existing independent review and evidence gates. Isolated tool execution remains a separate milestone.
