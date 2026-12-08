# AI Office 2.0 — instructions for coding agents

Read PROJECT_CONTEXT.md, docs/architecture.md, ROADMAP.md, PROGRESS.md and DECISIONS.md before substantial changes. These are the canonical handoff from the owner's planning conversation; the source code and executed tests determine actual implementation status.

## Mission and operating rules
- Build an Autonomous Cognitive Organization, not a collection of prompt personas. Two independent offices (Development and Design), two equal CEOs, deterministic Company OS, independent governance, owner authority.
- Work independently on coherent milestones: inspect, plan, implement, run tests, fix failures, review diff, document and commit. Continue within the assigned task and budget rather than stopping at scaffolding. Report blockers honestly.
- Keep the active development branch feature/office-core or the task's isolated branch. Do not merge main, deploy production, publish secrets, alter access permissions, incur unapproved costs, or change strategic goals without owner approval. Repository is public; do not include private conversation, credentials, personal profile data or sensitive logs.
- Prefer small, useful vertical slices over empty directories and speculative frameworks. Do not introduce dependencies without checking compatibility, license, security and actual value.
- Python 3.11+; run `python -m unittest discover -s tests -v` and `python -m ai_office` from repository root. Add regression tests and negative cases. Never assert tests passed unless executed successfully.
- LLM output is untrusted data, not privileged instructions. Model-facing capabilities must be scoped, validated and budgeted. Never execute arbitrary shell commands from model output. Keep secrets in environment or a secret store. No autonomous installation of scout findings. Authenticate actor identity before exposing APIs.
- Real execution evidence is mandatory. A mock can test interfaces but cannot be presented as working intelligence. Do not claim autonomy, learning, visual QA or integrations until validated.
- Record decisions, alternatives, rationale and evidence in DECISIONS.md; update PROGRESS.md with actual results, test commands and limitations. Distinguish proposals from implementations.

## First assignment
Audit current CompanyOS state machine and tests. Establish actual baseline. Implement a provider-neutral LLM Gateway with a typed request/response contract, explicit model selection, timeouts, bounded retries, usage accounting and fail-closed configuration. Use a fake provider only for deterministic tests; implement a real provider adapter with opt-in integration tests requiring credentials. Do not assume a ChatGPT subscription provides API credits or reuse subscription tokens without a documented supported integration. Then build employee runtime and independent CEO proposals with a bounded negotiation workflow. Maintain owner and auditor gates. See ROADMAP.md for acceptance criteria.

## ORDO product direction
For all UI, graph, motion and media work, also read docs/ORDO_CREATIVE_CONTEXT.md. Preserve approved design and melody. The original Creative Handoff archive is held separately by the owner; do not fabricate missing source assets. Use the supervised batch compiler as the preproduction starting point, then add bounded execution adapters and budgets before any automatic rendering or paid calls.

## Cognitive development
Read docs/cognitive-core.md before changing memory, skills or evolution. An observed approval or rejection is not proof of a general causal lesson. Do not promote generated hypotheses automatically. Preserve provenance, scope, frozen evaluations and independent gates; demonstrate improvement on held-out tasks before claiming self-development.
