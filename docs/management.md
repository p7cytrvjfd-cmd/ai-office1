# Management Engine pilot

A deterministic delegation control plane for the existing Development and Design offices. Manager profiles are fixed IDs, not launched LLMs or extra specialists. Existing engineer/designer workers still execute. Media Production roles, actual strategic manager inference, workload scheduling and UI controls are future work.

Enable per-project managed mode explicitly. Legacy projects retain the previous CEO assignment rules. Owner can always assign; in managed mode a non-owner assignment must come from an authorized ancestor of the specialist, with a valid grant chain and managed evidence. Only owner can enable a project. Owner grants CEOs; each manager can grant its direct managerial report. Each assignment consumes one task from the assigning manager and every ancestor grant (up to CEO). Sibling grants do not reserve separate quotas; the shared ancestor limits are enforced on every assignment. Limits are cumulative, not concurrency slots or monetary amounts. Existing work is not cancelled by revocation. Revoking an ancestor immediately blocks future delegated assignments below it. No role may issue itself a grant or authorize a different office. Grants are immutable and revoked grants cannot be reactivated in this pilot.

Commands from the repository root (PROJECT_ID is an existing project):
```sh
python -m ai_office.management --db office.db enable --project PROJECT_ID
python -m ai_office.management --db office.db grant --project PROJECT_ID --actor owner --manager dev-ceo --task-limit 10
python -m ai_office.management --db office.db grant --project PROJECT_ID --actor dev-ceo --manager dev-coo --task-limit 8
python -m ai_office.management --db office.db grant --project PROJECT_ID --actor dev-coo --manager dev-head --task-limit 6
python -m ai_office.management --db office.db grant --project PROJECT_ID --actor dev-head --manager dev-lead --task-limit 4
python -m ai_office.management --db office.db assign --project PROJECT_ID --actor dev-lead --assignee engineer --goal "Draft the API contract"
python -m ai_office.management --db office.db status --project PROJECT_ID
python -m ai_office.management --db office.db revoke --project PROJECT_ID --actor owner --manager dev-ceo
```

Design equivalent: design-ceo -> design-coo -> design-head -> design-lead -> designer. Direct assignment by an authorized higher manager is allowed; that assignment consumes only its own and its ancestor quotas. Task creation and queue insertion through assign are atomic. All normal CompanyOS task creation paths use the same authority check. Existing owner-authorized batch compilation remains owner-authorized, not delegated. The auditor is outside the hierarchy. Owner approvals, artifact access, dependency permissions and monetary budget configuration remain unchanged. Management status provides grant history and effective remaining task capacity; overview API returns raw grant rows and task graphs label managerial actors, but does not yet draw a new interactive hierarchy.

CLI actor arguments are trusted operator assertions, not authenticated identities. Do not expose this directly to autonomous models or remote clients. This slice adds no model calls or paid operations. Seven regression tests are authored; execution pending. Before further autonomous execution, run the entire suite, validate actual Blender, integrate budget coverage for other paid entry points, and design authenticated capabilities for manager proposals.
