# Automatic Hypothesis Generator v0.1

Supervised, single paid inference for a pending investigate_failure lead and an explicitly selected skill in the same project/specialist scope. The existing competency-gap leads and external-source leads are not automatically converted in this version. Research policy must be enabled. No production tasks/jobs/render jobs or unresolved inference at admission; a new client job can arrive after admission, and inference is not preempted. One running hypothesis globally, one attempt per inbox lead (including failure). No retry or automatic re-opening. Existing research search ticks are mutually excluded at admission.

Preview shows exactly the text context: current practice, source event and digest, bounded task goal and auditor rejection reason. It excludes raw artifact bytes, project brief and external source content. Review before allowing any external provider call: task goals, practices and reviewer comments may contain confidential information; no automatic redaction or guaranteed injection defense. The model receives only text and cannot access tools or self-grant permissions. The response must contain exactly four bounded strings: practice, rationale, prediction, test_plan. This is a proposed improvement, not a measured result. No holdout inputs are supplied by this generator.

The existing project BudgetLedger now recognizes a running hypothesis bound to the exact source task, provider and model, in addition to ordinary specialist claims. It reserves before inference and records reported cost, or blocks the project on uncertain cost. There is no separate research spending allocation yet and no provider-side hard price ceiling. Generation shares the project's ordinary configured budget; use a dedicated authorized research project/skill scope where appropriate. No automatic paid retries. Unknown charges require reconciliation before conversion. The owner must explicitly convert a still-current, intact proposal to a SkillRegistry candidate. This is not promotion; frozen experiments, independent review and owner promotion remain mandatory. Conversion records the research inbox item as resolved. Rejection records a verdict; failed/rejected leads are not automatically retried. Recovery requires stopped-process confirmation and never releases reserved charges.

```sh
python -m ai_office.hypothesis --db office.db preview --inbox ITEM_ID --skill SKILL_ID
python -m ai_office.hypothesis --db office.db generate --inbox ITEM_ID --skill SKILL_ID --provider openrouter --model MODEL --allow-provider-calls
python -m ai_office.hypothesis --db office.db status --project PROJECT_ID
python -m ai_office.hypothesis --db office.db convert --run RUN_ID
```

Trusted local operator API only. No background daemon, automated model experiment, automatically selected skill, or automatic hypothesis promotion. Seven regression tests authored; not run in this connector session. No real paid calls were made. Next: trusted model acquisition for paired experiments with fixed model/request provenance, per-experiment spending reservations and repeated held-out evaluation.
