# Autonomous Research Scheduler pilot

A bounded idle-time planner. Disabled by default. Owner must configure a per-project interval (60–86400 seconds), daily tick quota (1–24, UTC day), and optional public search query; configuration pauses execution until explicitly enabled. Only owner can enable/disable, run or recover. The scheduler writes research inbox records rather than normal specialist jobs. It never calls LLMs, runs experiments, installs software, approves findings or promotes skills. Local observations and unreviewed research metadata are considered first; intact rejected task artifacts create investigation leads, unreviewed pinned sources create screening leads. Neither is a proven cause or positive screening verdict. At most one local opportunity per tick.

Global admission is conservative: any queued/running/revision task, queued/running specialist or native render job, or unresolved inference reservation defers a new tick, even in another project. This can starve research while work waits on approval/dependencies or an abandoned task remains queued; clear real blockers rather than bypass priority. Tasks in review/awaiting owner are not themselves considered busy. Priority is checked transactionally at admission only; a client job arriving during an external search is not blocked, and that search is not preempted. Other subsystems do not yet share a global resource lock.

If local work is exhausted, an explicitly network-enabled tick can make one bounded public GitHub search (up to five leads, no pinning or retries). Use only generic public terms in configured queries; there is no automatic confidentiality classifier. The research inbox deduplicates leads by project and source key. A search hit is not a pinned source or a vetted tool. Manually pin and screen it using ResearchRegistry. Dismissed inbox entries remain deduplicated; no automatic reopening or completion workflow yet.

One running external research tick across the database, durable before the network request. Failed, abandoned and discarded ticks count toward daily quota and cooldown. Disabling does not kill an in-flight request; results are discarded if policy is disabled or the query changed when returning. Recovery requires trusted confirmation the old process stopped; stale completions are fenced. A crash leaves a running tick until recovered. No automatic restart or background service. Quotas are per project, not a global network rate budget; public GitHub limits still apply. No API model charges, but ordinary compute/network costs exist.

```sh
python -m ai_office.research_scheduler --db office.db configure --project PROJECT_ID --interval-seconds 900 --daily-ticks 4 --public-query "agent evaluation framework"
python -m ai_office.research_scheduler --db office.db enable --project PROJECT_ID
python -m ai_office.research_scheduler --db office.db tick --project PROJECT_ID
python -m ai_office.research_scheduler --db office.db loop --project PROJECT_ID --iterations 20 --poll-seconds 60 --allow-network
python -m ai_office.research_scheduler --db office.db status --project PROJECT_ID
python -m ai_office.research_scheduler --db office.db disable --project PROJECT_ID
```

The foreground loop is finite and exits on disabled state or Ctrl-C. It is not installed as a daemon or started by the application. The trusted local operator may use an external scheduler after validation. Seven regression tests authored, not executed in connector session; no real scheduled or paid calls. Next: explicit completion/pin handoff, task-aware opportunity prioritization, competency assessment, budgeted model proposals and experiment acquisition. See research-engine.md and skill-evolution.md.

## Competency-driven leads
After recorded failure leads, the scheduler can now create a deduplicated competency-gap lead from an explicitly configured target and intact current-version trial reports. See [competency-engine.md](competency-engine.md). No paid training is launched.

## Model-assisted proposals
See [hypothesis-engine.md](hypothesis-engine.md): a pending failure lead can be explicitly sent to a budgeted hypothesis generator. The scheduler does not invoke the paid generator itself.
