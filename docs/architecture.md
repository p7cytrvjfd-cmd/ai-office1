# AI Office 2.0 — Architecture baseline
Status: proposed architecture; Phase 1 control-plane slice implemented.

## Organization
The Owner sets goals and grants authority. Company OS is deterministic code, not a third CEO. Development CEO and Design CEO lead independent offices and negotiate via explicit proposals, objections and decisions. Independent Governance can reject both offices' work. Owner retains control of strategic changes and critical operations.

Initial staff: Development CEO, Design CEO, Full-Stack Engineer, Creative Engineer, Independent Auditor. Future roles are activated as needed, not permanently running.

## Intelligence
Each employee has stable identity, scoped memory, goals, competencies, tools, evaluation and a replaceable model. Shared intelligence includes World Model, Owner Intelligence, Context Engine, Evidence Engine, Decision Engine, Simulation Engine and Quality Engine. Memory covers working, episodic, semantic, procedural, visual, failure, owner and organizational knowledge, with provenance, version, access scope and confidence. Owner preferences are distinct from inferred hypotheses and project requirements. Critical decisions require independent assessments before discussion.

Quality gates use reproducible evidence (tests, measurements, screenshots, source references); critical failures block acceptance regardless of aggregate score. Visual Lab uses browser-based tests and multimodal review. Research scouts propose vetted tools and skills, not automatic installation. Evolution experiments use isolated branches, regression evaluations and owner approval for core changes.

## Control plane
Company OS owns task state, persistence, authorization, audit, scheduling, budgets, recovery, cancellation and approvals. LLM outputs are untrusted proposals, not privileged commands. Internal identities must be authenticated at the future API boundary. Tool calls must be mediated by scoped authorization, sandbox and explicit approvals for high-impact actions. No secrets in source or memory. Autonomy levels: manual, supervised, autonomous, proactive, evolutionary; all bounded by permissions and budgets.

## Roadmap
1. Company Core: persistence, task state machine, identity, events, then budgets, scheduler, LLM gateway and authenticated API.
2. First Intelligence: two CEOs, engineer, designer, independent auditor; independent proposals and bounded revisions.
3. Execution: GitHub, isolated coding workspaces, browser and reproducible tests.
4. Cognitive System: memory, owner profile, evidence and evaluation.
5. Research & Evolution: vetted experiments, competency evaluations and rollback.
6. Dashboard: activity, decisions, approvals, memory explorer, model arena and replay; display observable actions, not hidden model reasoning.
7. Full Company: dynamic teams, multiple projects, bounded proactive autonomy.

Technology decisions: Python and SQLite for the first local slice. PostgreSQL/pgvector, LangGraph, OpenHands SDK, MCP, Playwright, LiteLLM, FastAPI and other dependencies remain candidates pending compatibility, licensing and measured need.
