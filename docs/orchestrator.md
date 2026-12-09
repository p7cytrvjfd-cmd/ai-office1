# Autonomous Orchestrator v0.1

A finite owner-invoked dispatcher for existing authorized queues, not an autonomous CEO or daemon. Read-only planning and authenticated local GET /api/dispatch/PROJECT_ID show next action, blockers, pending reviews and latest 100 dispatch records. No model calls, rendering or research are performed by planning. Runtime advances at most 1–20 dispatch steps per invocation. One step is one specialist call, one render, one learning transition (which may itself acquire 6–12 model responses), or one research tick. This is a step cap, not a call count or hard monetary cap. Existing project and trial reservations govern costs.

Priority: within the selected project scan up to 100 queued jobs in FIFO order for an admissible route, then existing queued render, then idle learning transitions and scheduler. Blocked jobs are reported, not auto-retried. More than 100 queued jobs without a ready route causes an explicit scan-limit block. No cross-project claim. Research additionally checks global production priority. Any running downstream claim or dispatch blocks new dispatch; unresolved selected-project billing blocks all dispatch actions. This conservative sequential policy can starve work until operator recovery, review or configuration. Existing operator APIs remain available independently and do not acquire the dispatcher lock; the dispatcher is not a global distributed lock. The regular dispatch path does not create jobs, make CEO decisions, edit workspaces, choose skills or approve results. The opt-in workspace and media paths below add scoped review actions. Rendering only uses previously approved/enqueued scenes. Render validation is repeated on claim.

Run is offline by default: paid inference requires --allow-provider-calls, native rendering --allow-render, public GitHub search --allow-network. A missing permission stops the selected action rather than silently substituting another. Plans are logged with digests before execution, exact job/project identity enforced by underlying queues, and actual summaries persisted. Underlying gates recheck state and budget. Policy changes after admission are not cancellation. Stop on failure, blocked/deferred/idle downstream result or limit. Never automatically replay an interrupted step. Owner confirms stopped process before recovery; underlying claims and unresolved billing must be recovered separately. No new tool credentials or spending authorization are stored.

```sh
python -m ai_office.orchestrator --db office.db plan --project PROJECT_ID
python -m ai_office.orchestrator --db office.db run --project PROJECT_ID --max-steps 5
python -m ai_office.orchestrator --db office.db run --project PROJECT_ID --max-steps 5 --allow-provider-calls --allow-render
python -m ai_office.orchestrator --db office.db history --project PROJECT_ID
```

Seven integration tests use fixture provider and render bytes, not real inference or media rendering. CI verification is separate. Next: integrate the real owner portal screens, explicit task creation/delegation workflows, opt-in deployed service and real controlled end-to-end model runs.

## Media concept review

```sh
python -m ai_office.orchestrator --db office.db run --project PROJECT_ID --max-steps 4 --allow-provider-calls --media-auditor-model AUDITOR_MODEL
```

When explicitly enabled, the dispatcher schedules a review of the current concept submission of a production batch. The auditor uses a model distinct from the concept author. ORDO reserves the call in the project budget. The auditor selects a line number, and ORDO attaches the corresponding text from the exact submission. A rejection queues one revision with the finding and previous version in context. A second rejection leaves the task in revision for inspection. A pass sends the concept to the owner. The next stage starts after owner approval. Insufficient evidence leaves the concept in review. An incomplete or interrupted audit stays in the journal.

This checkpoint covers the concept stage. Later script, storyboard, scene and video approval still use their current workflows.

## Supervised workspace run

Use the workspace preview to approve one queued job with `python-project-summary`, `portal-project-focus` or `portal-responsive`. Supply its exact project, job, model and approval digest. Choose a distinct auditor model. Both calls reserve against the project budget. Each invocation grants provider access and permission for the selected checker separately.

```sh
python -m ai_office.orchestrator --db office.db workspace-run --project PROJECT_ID --job JOB_ID --model EDIT_MODEL --auditor-model AUDIT_MODEL --approve-sha256 PLAN_SHA256 --allow-provider-calls --allow-container
```

For a portal CSS job, use `--allow-browser` to run the browser stage. The profile compares the frozen baseline and submitted stylesheet at desktop and mobile widths in Chromium. The check uses the static portal shell with JavaScript disabled.

Repeat the same command to continue after a saved stage. The dispatcher reads the existing job, submission, verification report and audit packet before scheduling the next action. It runs up to three stages by default. A failed check sends the task to revision with the failing case or browser measurement. A positive audit sends the exact version to the owner. Acceptance remains explicit. Automatic re-enqueue and paid replay after an interrupted or invalid audit are disabled. After a process interruption, verify that the process stopped and use dispatcher recovery. An ambiguous provider charge still requires budget reconciliation. If funds run out before the audit reservation, a later run can continue from the existing report once the owner updates the budget.
