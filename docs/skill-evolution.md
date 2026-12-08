# Skill Registry and supervised Evolution Controller v0.1

A skill is a versioned, bounded textual practice scoped to one project and specialist. It is reference material, not executable code or permission. Owner registers an explicit baseline; the baseline is not claimed to be proven optimal. A specialist or owner proposes a challenger linked to an intact observation from Cognitive Core. Candidates never enter worker context just because they were proposed.

The owner freezes a trial with the current baseline and challenger digests, generation counter, distinct training and holdout case SHA-256 digests, evaluation protocol, minimum number of paired wins, and maximum total reported test cost in integer USD microdollars. At least three holdout cases. Used holdout digests cannot be reused in later trials of the same skill. Digest disjointness detects identical registered cases, not semantic leakage; the operator must maintain independent datasets outside agent access. The controller does not execute a benchmark or enforce its spending cap before execution; the cap is a post-run acceptance criterion. Do not run paid tests without separately authorized and enforced budget.

For each holdout case an external trusted evaluator records baseline and challenger pass/fail, critical failure flag, and measured cost under the same protocol. Submit the exact JSON report as a managed artifact in the same project, then obtain the normal independent auditor verdict and owner approval. The controller checks the approved report digest, full paired case coverage, strict schema, no duplicate cases, minimum wins, zero regressions, zero challenger critical failures, and total cost within frozen threshold. It does not infer whether the supplied measurements are truthful; the independent evaluator and reviewer must inspect real execution evidence. No statistical significance claim from a three-case pilot. A failed challenger is retained in history without promotion.

Python API (trusted operator, existing CompanyOS instance):
```python
from ai_office.skills import SkillRegistry, digest
registry = SkillRegistry(company)
skill = registry.register("owner", project_id, "designer", "Responsive layout",
                          ["responsive", "layout"], "Check desktop layout")
candidate = registry.propose("designer", skill, source_event_seq,
                             "Check desktop and narrow mobile overflow")
trial, plan = registry.plan("owner", skill, candidate,
    training=training_case_digests, holdout=holdout_case_digests,
    min_wins=1, max_total_micros=100000,
    protocol="Fixed model and browser runner; same checks and limits")
# External evaluation and independent review produce an approved report artifact.
result = registry.record_report("owner", trial, report_task_id, report_submission_id)
if result["eligible"]:
    registry.promote("owner", trial)  # Explicit owner action only.
```

Report schema: {"plan_sha256": digest(plan), "cases": [{"case": case_digest, "baseline": {"passed": true, "critical": false, "cost_micros": 0}, "challenger": {"passed": true, "critical": false, "cost_micros": 0}}, ...]}. The example shows structure only; do not fabricate costs or pass results.

Status, report registration, promotion and rollback are also exposed via python -m ai_office.skills --db office.db --help. Initial registration/proposal/planning currently use the Python API. A promoted version is used for matching worker tasks in that project and specialist scope, up to three practices and 3 KB, subject to request size. Each attempt freezes its exact selected versions and digests. Rollback restores the parent and increments generation, preventing stale trial reactivation. All authority stays in deterministic code. No automatic optimization, cross-project promotion, tool installation or training of model weights.

Next: build an executable evaluation runner using actual browser/code/scene checks; version datasets and runner environments, collect signed measurement reports, test budgets before execution, compare memory/skill on/off with repeated held-out runs, then connect the existing GEPA academy and research scouts. Only claim improvement after real independent results.

## Offline experiment protocol
See [experiment-lab.md](experiment-lab.md) for real deterministic checks of supplied scene responses, reproducible evidence and native-protocol report binding. Automated model acquisition is still pending.
