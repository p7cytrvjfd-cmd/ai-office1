# ORDO Knowledge Graph v0.1

Read-only graph projection from the authoritative SQLite ledger, not an inferred semantic world model. No new database dependency or duplicate facts store. Each node has a typed identity and each edge names the source table and record key. Project isolation is enforced before projecting records. Missing/out-of-scope endpoints are not loaded. Owner and auditor only; CLI actor identity is a trusted local assertion, not authentication.

Nodes: project, employee, task, artifact version referenced by an observation, accepted/rejected observation, memory record, skill, skill version, paired trial, offline scene experiment, research source, research hypothesis. Edges are recorded relationships, not causal inference. Candidate knowledge remains distinct from approved memory; active version is distinct from challenger; reported eligibility is not independent confirmation of improvement. Integrity indicators check stored digests or evidence bytes; they do not establish truth, authenticated provenance, or causal attribution. Raw artifact content, memory bodies, skill practice text, research rationale and raw model responses are excluded from the graph payload. Task goals and labels can still contain project data: do not publish this payload.

CLI:
```sh
python -m ai_office.knowledge_graph --db office.db --project PROJECT_ID
python -m ai_office.knowledge_graph --db office.db --project PROJECT_ID --center skill/SKILL_ID --depth 2
```

Neighborhood is an undirected traversal up to four hops with directed relationship metadata retained. Whole-project graph is limited to 3000 nodes and 12000 edges; oversized graphs fail explicitly rather than silently dropping nodes. The local authenticated owner portal exposes GET /api/knowledge/PROJECT_ID through its existing session checks. No graph screen has been added to the portal yet. A consistent SQLite transaction is used; no network or model calls.

Next: scalable pagination and indexed graph queries, explicit conflict/temporal facts, task-context evidence retrieval and a real graphical UI. Do not automatically feed the entire graph to agents. No embedding search, cross-project learning, causal reasoning, automatic discovery of links or autonomous scheduling. Four regression tests authored, not executed in connector session; full repository test run remains pending.
