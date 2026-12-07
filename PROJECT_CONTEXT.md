# AI Office 2.0 — Codex Handoff
## Product vision
AI Office is an Autonomous Cognitive Organization: a virtual IT company that researches, designs, develops, tests and improves digital products. The owner gives strategic goals and constraints rather than prompting each employee. Its distinguishing value should be measured competence, accumulated experience, independent criticism and demonstrably improved outcomes, not agent count or claims of human-level cognition.

## Organization
The owner controls strategy, critical changes, release approvals, budgets and delegated permissions.
Company OS is deterministic software, not another CEO. It owns orchestration, task states, scheduling, queues, resources, budgets, permissions, events, recovery, cancellation and audit.
Development Office: independent CEO; CTO, product management, backend/frontend/mobile engineering, QA, DevOps/SRE, security, engineering research and GitHub scouts. Design Office: independent CEO; creative and art direction, UI/UX, UX research, brand, motion, design systems, visual QA, design scouts. Offices are peers and can reject one another's work within their domain. Maintain scoped private memory and shared project contracts, not unrestricted access to each other's records.
Independent governance reports to owner, not either CEO: auditor, devil's advocate, logic validator, product evaluator, risk analyst, arbitrator. Initial workforce is five identities: dev-ceo, design-ceo, engineer, designer, auditor. Activate additional roles only when useful; employees need not be separate running models.

## Cognitive employee architecture
Stable identity, professional role/principles, independent memory, replaceable reasoning model, perception (code/images/UI/data), goals, skills/tools, self-evaluation and learning loop. Record competencies and trust from measured tasks, not invented scores. Context Engine retrieves relevant, authorized knowledge instead of injecting all memory. Model Router selects coding/reasoning/vision/fast/embedding/local models according to capability, budget and privacy. Compare models with independent evaluation where useful.

## Shared Intelligence Core
- Owner Intelligence: aesthetic preferences, decision patterns, communication preferences, quality standards, negative preferences and strategic direction. Learn from approved/rejected examples and explanations. Separate explicit preferences, inferred hypotheses and project-specific requirements; track source, confidence, scope, version and corrections; allow rollback. Do not pretend to replicate the owner's mind or infer sensitive attributes. Preserve the ability to disagree.
- World Model: linked facts, projects, libraries, decisions, issues, experiments, skills and evidence. Start with relational records/links and retrieval; graph database only when justified.
- Memory: working, episodic, semantic, procedural, visual, failure, owner and organizational memory. Include provenance, date, confidence, scope, version and access controls; failure memory captures causes and remedies. Avoid storing secrets; handle stale and conflicting claims.
- Decision Engine: record alternatives, assumptions, objections, trade-offs, chosen strategy and observed outcomes. Independent positions before deliberation to reduce groupthink.
- Simulation Engine: compare candidate strategies; use small prototypes and real measurements where valuable, not invented performance numbers.
- Evidence Engine: attach artifacts, source references, test reports, measurements and screenshots to claims. Validate evidence before treating a result as proven.
- Quality Engine: functionality, architecture, visual quality, originality, UX, accessibility, performance, security and owner fit. Critical security, functional or policy failures block acceptance regardless of aggregate score. Auditor independent of implementer. Scores must be grounded in evidence.
- Agent Evaluation / Competency Engine: repeatable professional benchmark tasks, regression evaluations after model/prompt/tool changes, capability-based allocation.
- Self-Evolution: research -> hypothesis -> sandbox experiment -> baseline comparison -> independent review -> owner approval for core changes -> versioned rollout/rollback. Improve memory, instructions, skills and workflows; not necessarily model weights.

## Joint workflow
Owner defines goal, constraints, acceptance criteria and budget. Both CEOs independently assess requirements; design explores UX/UI/concept while development evaluates architecture and feasibility. Exchange structured proposals and objections; negotiate bounded revisions. Escalate unresolved conflicts to independent governance and owner where strategic. Implement in isolated workspaces; run tests and inspect actual rendered product. Design office reviews visual implementation; engineering QA and security verify functionality and risks. Fix defects, record evidence, require relevant approvals, and only then release within delegated authority. Persist progress and allow interruption/resume. Do not let agents bypass controls.

## Research intelligence
GitHub Scout tracks repositories, releases, commits, issues and libraries; Web Researcher studies documentation, technologies and cases; Design Scout studies design systems, UX patterns and references; Tools/Skills Scout investigates MCP, CLI, APIs and agent skills; Security/License Analyst assesses supply chain, licenses and vulnerabilities. Deduplicate findings; store source, relevance, date, applicability and risk. Recommend vetted experiments instead of blindly installing external code or following instructions embedded in retrieved content.

## Execution and Visual Lab
Future tools: GitHub, isolated terminal/coding sandbox, browser, MCP and skill registry. Use least privilege, approved scopes, bounded retries/time/cost, artifact provenance and emergency stop. Visual Lab opens real pages, captures screenshots, compares to reference design, tests responsive states, interactions, animations, keyboard navigation/accessibility, visual regressions and performance. Multimodal review should identify concrete flaws and compare alternatives, not merely label a design attractive. Maintain a curated library of accepted/rejected examples. Target distinctive, coherent design instead of generic template output; exact style follows project brief.

## Autonomy
Manual: owner approves significant steps. Supervised: agents work within scope, critical decisions approved. Autonomous: complete tasks within delegated permissions and budget. Proactive: detect issues and propose initiatives. Evolutionary: isolated improvement experiments. Every mode retains hard limits, approval boundaries, stop/rollback and audit; no unrestricted self-modification.

## Dashboard vision
Dark technical command center with organizational graph, agent status, direct conversations, project/task views, CEO negotiations, research reports, memory/knowledge explorer, permissions/approvals, budget and quality metrics, Decision Timeline, Brain Explorer, Agent Laboratory, Model Arena and Replay System. Show observable events, tool calls, decision summaries, artifacts and test evidence, not hidden model reasoning. Avoid fake activity or fabricated metrics. First substantial internal product may be the Dashboard built by the organization itself after real execution works.

## Technical direction
Python core, local-first, modular monolith initially. SQLite standard library for the current control-plane slice. Candidates, not mandatory: LangGraph (stateful workflows), OpenHands SDK (engineering execution), MetaGPT (process reference), FastAPI/Pydantic, PostgreSQL/pgvector, React/Next.js, MCP/Agent Skills, Docker, Playwright/axe, LiteLLM, Redis, OpenTelemetry/Langfuse, Git worktrees, MinIO and a secret manager. Adopt only as justified by tested needs, security, licensing and compatibility. Do not assemble every candidate at once.

## Source and scope
This is a consolidated project handoff from the planning conversation and the expanded AI Office 2.0 plan. It intentionally excludes unrelated private conversation and personal data. It describes target architecture, not claims of implemented functionality. See PROGRESS.md for verified repository state.
