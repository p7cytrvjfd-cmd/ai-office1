# Continuous Learning Runtime v0.1

A durable, operator-invoked state machine across research inbox, hypothesis generation, skill registry, paired acquisition, deterministic evaluation, independent review and promotion. First vertical slice is the engineering scene-contract protocol. Existing scheduler produces a pending investigate_failure lead; owner chooses the corresponding skill and enrolls a cycle with 3–6 private holdout cases, disjoint training case hashes, explicit hypothesis/experiment model IDs, minimum wins and positive experiment cost limit. The project must have a configured budget and enabled research policy to advance. Hypothesis cost is separate from the trial limit but shares the project ledger. Holdouts are not supplied to hypothesis generation. Keep the dataset private and representative; hash disjointness alone does not prove independence.

One cycle per lead, immutable config digest, baseline and generation. Status derives from durable downstream records, not an invented progress counter. Each tick advances at most one stage: generate proposal (explicit provider opt-in), wait for owner conversion, freeze trial, acquire paired responses (explicit provider opt-in), wait for normal auditor and owner report approval, register reviewed report, wait for explicit promotion if eligible. No improvement, failed acquisition, rejected/replaced report, stale baseline and unknown billing stop advancement. Never retry an interrupted paid attempt automatically. Existing recovery and billing reconciliation APIs remain authoritative. Rollback is separate and never silently re-promotes an old trial. No externally supplied report substitution for a runtime acquisition.

Pause/resume is an admission control, not a process kill or resource lock. Existing subsystem uniqueness and budget gates protect paid attempts; concurrent ticks may fail on stale/duplicate transitions, never automatically replay. Pause or policy change after admission may not stop already admitted work. This is not a daemon and does not automatically choose skills, generate private holdouts, authorize external disclosure, or review/approve its own outputs. No live calls in development. A separate production orchestrator is still needed.

```sh
python -m ai_office.learning --db office.db enroll --inbox ITEM --skill SKILL --cases private_cases.json --training training_hashes.json --provider openrouter --hypothesis-model MODEL --experiment-model MODEL --min-wins 1 --max-total-micros 100000
python -m ai_office.learning --db office.db status --cycle CYCLE
python -m ai_office.learning --db office.db tick --cycle CYCLE --allow-provider-calls
python -m ai_office.learning --db office.db convert --cycle CYCLE
python -m ai_office.learning --db office.db tick --cycle CYCLE
# Next explicit paid tick acquires paired results.
# Independent auditor and owner review the existing report task.
python -m ai_office.learning --db office.db tick --cycle CYCLE
python -m ai_office.learning --db office.db promote --cycle CYCLE
```

Local authenticated portal GET /api/learning/PROJECT_ID exposes the latest 100 cycle states, not raw holdout cases or prompts. No UI screen yet. The six integration tests use fixture replies; they are not evidence of real model improvement. See CI result for actual verification.
