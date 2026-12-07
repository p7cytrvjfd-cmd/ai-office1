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
