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

## Current assignment — Execution Layer
Read [docs/CODEX_HANDOFF.md](docs/CODEX_HANDOFF.md) first for the latest owner direction, verified checkpoint, module map and acceptance criteria. The older planning documents describe the target architecture and historical milestones; the current handoff supersedes their obsolete next-step instructions. Do not rebuild the existing gateway or queue. Audit and extend the current implementation. Keep the work in the existing development branch or a clearly scoped child branch. Do not overwrite parallel work.

## ORDO product direction
For all UI, graph, motion and media work, also read docs/ORDO_CREATIVE_CONTEXT.md. Preserve approved design and melody. The original Creative Handoff archive is held separately by the owner; do not fabricate missing source assets. Use the supervised batch compiler as the preproduction starting point, then add bounded execution adapters and budgets before any automatic rendering or paid calls.

## ORDO motion pilot — creative handoff
For the two-film pilot, read docs/ORDO_REFERENCE_ANALYSIS.md, docs/ORDO_MOTION_PILOT.md and creative/motion_pilot.json together. Apply the reference-derived motion grammar, not just generic style keywords. Require shot-level identity, spatial continuity, causal transformations and evidence-linked creative review. The detailed analysis is a working direction, not a measured or final approved standard. Preserve the approved keyframe chain, owner budget and human gates. Do not upload private reference recordings or treat request previews as rendered films.

## Cognitive development
Read docs/cognitive-core.md before changing memory, skills or evolution. An observed approval or rejection is not proof of a general causal lesson. Do not promote generated hypotheses automatically. Preserve provenance, scope, frozen evaluations and independent gates; demonstrate improvement on held-out tasks before claiming self-development.
