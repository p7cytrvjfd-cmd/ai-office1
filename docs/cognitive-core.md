# ORDO Cognitive Core — evidence-first memory pilot

This is the first persistent memory slice, not model training or demonstrated autonomous improvement. The existing academy GEPA pilot is separate and remains relevant.

## Architecture
1. Observe actual task events and artifact versions (implemented).
2. Propose candidate lessons linked to an observed outcome (implemented, manual).
3. Validate candidate claims and compare methods against holdout tasks (future general evolution controller; existing narrow CEO academy experiment).
4. Authorize a version for retrieval (implemented, owner verdict; not a benchmark certification).
5. Retrieve relevant approved records in a bounded context (implemented).
6. Freeze the supplied context and measure effects in subsequent evaluations (snapshot implemented; causal measurement pending).
7. Retire bad versions, retain history (implemented; rollback requires a new approved revision).

Eight named memory categories are supported by the record schema; this is not eight independent memory subsystems. Episodic/failure observations automatically record real outcomes for project-scoped tasks with managed artifacts. A rejection is a recorded auditor judgment, not proof of its cause. Acceptance is a recorded owner approval, not proof of general effectiveness. Legacy tasks without stored artifacts or projects are excluded.

All candidate records require an observed outcome and source digest. Specialists may propose only from their own outcomes; owner preferences require an explicit owner proposal. Only the owner can approve, reject, supersede or retire a record. No LLM-generated lesson is automatically trusted. Retrieval is same project AND same specialist, lexical matching, up to five records and 4 KB JSON, with source integrity checks and a frozen per-job snapshot. There is no cross-client sharing, semantic embedding search, automatic global skill promotion or graph reasoning. The specialist worker treats retrieved text as untrusted reference data, not authority. No automatic provider calls or background research.

## CLI
```sh
python -m ai_office.memory --db office.db collect --project PROJECT_ID
python -m ai_office.memory --db office.db status --project PROJECT_ID
python -m ai_office.memory --db office.db propose --event EVENT_SEQ --kind procedural --title "Responsive layout" --body "Check narrow viewport overflow" --tag responsive --tag layout
python -m ai_office.memory --db office.db decide --record RECORD_ID --verdict accept --reason "Owner reviewed evidence and scope"
python -m ai_office.memory --db office.db retire --record RECORD_ID --reason "Withdrawn after regression"
```
Pass --previous RECORD_ID when proposing a revision. Approval atomically retires the prior active record. History is preserved. The CLI is a trusted local operator interface, not authentication. No retention policy or deletion API yet. Captured artifact bytes remain in the existing evidence store; memory observations point to them.

## Next research milestones
- Skill registry: typed, versioned practices with baseline/challenger identities, frozen datasets and measured metrics.
- Experiment controller: pre-registered thresholds, disjoint holdout cases, reproducible reports, cost caps, independent verdict, owner promotion and rollback.
- Knowledge graph: provenance-bearing typed relationships; distinguish hypotheses, observations, verified findings and preferences.
- Research scouts: bounded discovery, source/licence checks, no autonomous installs.
- Evaluation: paired tasks with/without memory, compare pass rate, critical failures, cost and intervention count. No claim of intelligence growth before measured evidence.

## Versioned skill pilot
See [skill-evolution.md](skill-evolution.md) for frozen paired trial plans, approved report ingestion, gated promotion, rollback and active practice retrieval. Benchmark execution and automatic candidate generation remain pending.

## Provenance graph pilot
See [knowledge-graph.md](knowledge-graph.md) for project-scoped recorded links and neighborhood queries. It is not a semantic knowledge graph or a replacement for memory retrieval.
