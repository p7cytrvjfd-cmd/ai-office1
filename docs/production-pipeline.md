# Production pipeline — first dependency slice

Owner-declared edges connect tasks inside a single project. A prerequisite must use managed artifacts. Edges are immutable once downstream execution is queued or started. Cycles and cross-project transfers are rejected. The downstream task starts only after all prerequisite tasks pass the existing auditor and owner gates. Its text worker receives the exact verified artifact versions, digests and goals. Unrelated queued jobs remain eligible. No model may grant itself authority to add an edge.

Example: create a project, create artifact-required idea and script tasks, call CompanyOS.add_dependency("owner", script, idea), enqueue both using JobQueue. Run idea, independently audit and approve it, then run script. Multiple independent idea/script chains can be queued together. The existing manual review requirement is intentional for this supervised pilot.

This slice does not yet create a whole batch from a brief, expose dependency controls in the portal, authorize automatic approvals, run Blender, or invoke Seedance. Text input is bounded to 48 KB; binary artifacts need a dedicated adapter. A damaged prerequisite fails closed and requires operator inspection. Next: persistent batch compiler with explicit stage contracts, registered tool adapters and budget-limited orchestration.
