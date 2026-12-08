# Production pipeline — first dependency slice

Owner-declared edges connect tasks inside a single project. A prerequisite must use managed artifacts. Edges are immutable once downstream execution is queued or started. Cycles and cross-project transfers are rejected. The downstream task starts only after all prerequisite tasks pass the existing auditor and owner gates. Its text worker receives the exact verified artifact versions, digests and goals. Unrelated queued jobs remain eligible. No model may grant itself authority to add an edge.

Example: create a project, create artifact-required idea and script tasks, call CompanyOS.add_dependency("owner", script, idea), enqueue both using JobQueue. Run idea, independently audit and approve it, then run script. Multiple independent idea/script chains can be queued together. The existing manual review requirement is intentional for this supervised pilot.

This slice does not yet create a whole batch from a brief, expose dependency controls in the portal, authorize automatic approvals, run Blender, or invoke Seedance. Text input is bounded to 48 KB; binary artifacts need a dedicated adapter. A damaged prerequisite fails closed and requires operator inspection. Next: persistent batch compiler with explicit stage contracts, registered tool adapters and budget-limited orchestration.

## Batch compiler
`python -m ai_office.batch --db office.db create --project PROJECT_ID --request-key order-001 --brief "Create distinct product videos" --count 10`
`python -m ai_office.batch --db office.db status --batch BATCH_ID`

Use an existing owner-created project. The owner request creates three tasks per item (concept, script, technical storyboard), using existing designer/engineer identities. All edges, jobs and events are committed atomically. A repeated request key with the same input returns the original batch; different inputs reject. Independent items do not depend on one another. Workers use the existing run-one CLI and require explicit provider-call permission; the compiler itself never calls a provider. Auditor and owner must approve every intermediate stage; revisions use the existing queue re-enqueue operation. A storyboard is not an MP4. No uniqueness guarantee between concepts, no automatic budget reservation, no portal integration, no render adapter yet.

## Native render pilot
See [native-render.md](native-render.md) for the explicitly invoked local adapter. It is not yet a batch stage or integrated render worker.
