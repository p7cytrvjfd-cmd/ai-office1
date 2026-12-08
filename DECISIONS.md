# Architecture decision log

Status terms: accepted direction, provisional, candidate. Record future decisions with context, alternatives, rationale, evidence, consequences and revisit conditions.

- ADR-001 — accepted direction: two independent peer offices and two CEOs, with owner sovereignty and independent governance. Neither CEO controls the other.
- ADR-002 — accepted direction: deterministic Company OS controls state, permissions, approvals, resources and events; LLMs provide proposals, not unchecked execution.
- ADR-003 — accepted direction: stable agent identity independent of model; dynamic workforce rather than always-running agents; model-neutral gateway.
- ADR-004 — accepted direction: evidence-based quality gates, independent initial positions, bounded negotiation, critical-failure veto, versioned learning and controlled evolution.
- ADR-005 — provisional implementation: Python 3.11+ and SQLite for first local control-plane slice, no mandatory third-party dependencies yet. Revisit PostgreSQL when concurrency/deployment requirements justify it.
- ADR-006 — candidate tools: LangGraph, OpenHands SDK, MCP, Agent Skills, FastAPI, Pydantic, pgvector, Playwright, LiteLLM and supporting infrastructure. No final adoption without evaluation.
- ADR-007 — accepted workflow: isolated development branch, tests and documented actual status, no merge/deployment or core self-modification without owner approval.
- ADR-008 — provisional integration: Codex develops project through GitHub handoff. ChatGPT subscription and model API access are distinct unless a documented supported integration explicitly permits use. No assumed free API or credentials in repository.
- ADR-009 — accepted data boundary: public repository contains only project-relevant non-sensitive documentation. Raw chats, personal profiles, keys and private logs stay out.

- ADR-010 — provisional: use a standard-library HTTPS Chat Completions adapter behind a typed provider protocol. The fixed origin, explicit route and lack of third-party dependencies fit a single text provider. Reconsider a routing library when a second provider requires shared capabilities. Reference: https://developers.openai.com/api/reference/resources/chat
- ADR-011 — provisional: one advisory meeting per task, independent initial positions then one simultaneous-context review per CEO. Persist intent before calling a provider, and escalate disagreement after the review. This bounds calls and keeps task acceptance separate. Consider longer negotiations after live evaluations show a need.

- ADR-012 — provisional: store bounded evidence bytes in SQLite in the task transition transaction. Each submission has a fresh ID, including resubmissions with identical content. This permits version-specific review, scope checks and atomic rollback without external storage. Keep the reference API for existing callers. Reconsider object storage when retention or artifact size requires it.
- ADR-013 — provisional: let the auditor request a scoped LLM finding on one text artifact. Validate quoted passages locally. Only trusted audit and owner calls can advance acceptance. Revisit automated recommendations after live evaluation against measured review quality.

- ADR-014 — provisional: serve the single-owner console on loopback from the standard library. Give each process a random bearer credential via the initial URL fragment. The client keeps it in tab session storage and removes the fragment from browser history. Check Host and write Origin, bind every mutation to the owner, and delegate approval to CompanyOS. Revisit a multi-user authenticated service before any remote deployment.

- ADR-015 — provisional: evaluate independent first positions on paired deployment constraints before calling any model or prompt improvement effective. Use frozen, task-scoped facts for bounded choices; keep answer keys outside inference context. Store tradeoffs and falsification tests for human assessment. This measures one observable decision skill. Revisit after collecting diverse tasks, observed outcomes and a baseline against alternative configurations.

- ADR-016 — keep third-party research candidates separate from bundled, versioned employee practices. Freeze the exact role-scoped practice before inference and expose its provenance in the graph. Evaluate each third-party adoption on a reproducible task.
- ADR-017 — add explicit OpenRouter routing for the council, advisory audit and evaluation through its Chat Completions endpoint. Use a separate environment credential and fixed origin; preserve the prior OpenAI default.
 - ADR-018 — Evaluate GEPA-generated role text in an isolated, capped run. Preserve source revisions of adapted practices, measure on separate holdouts, require independent artifact review and explicit owner activation, and preserve immutable meeting snapshots. Trial results apply only to the tested model and cases.
- ADR-019 — use SQLite transactions to claim one specialist job per task and commit the submission atomically with the job outcome. Gate all acceptance through Company OS. Prefer explicit recovery for interrupted inference and scope worker context to the selected project.
- ADR-020 — snapshot selected text files and accept unique, exact replacements. Submit hash-addressed file contents and diffs as review evidence and export only to a fresh directory. Keep generated execution outside the workspace worker and record external checks against the exact version.
- ADR-021 — delegate a workspace verdict only for a frozen diff and its operator verification reports. Fingerprint the complete packet before inference and recheck it inside the verdict transaction. This permits a reviewer to return actionable feedback while preventing late replies from accepting superseded evidence. Keep the general text inspection advisory and owner acceptance explicit.
