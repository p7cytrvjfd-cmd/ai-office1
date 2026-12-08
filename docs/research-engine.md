# Research Intelligence Engine v0.1

Read-only public GitHub discovery and a supervised research-to-skill bridge. No code download, package installation, autonomous model calls, background execution or access to private repositories. The fixed-host HTTPS client supports bounded search (1–10 public results) and explicit pinning (repository metadata + exact default-branch commit). No credentials, redirects or automatic retries. GitHub rate limits or network failures stop the operation. Use generic public queries, not private project details. Search ordering is recency, not quality or suitability.

```sh
python -m ai_office.research --db office.db discover --query "agent evaluation framework" --allow-network
python -m ai_office.research --db office.db pin --project PROJECT_ID --repository UKGovernmentBEIS/inspect_ai --allow-network
python -m ai_office.research --db office.db import --project PROJECT_ID --file examples/research-snapshots.json
python -m ai_office.research --db office.db status --project PROJECT_ID
```

The example snapshots are three actual public GitHub metadata/commit responses retrieved on 2026-12-09 local project date; midnight timestamps are date markers, not measured acquisition times. License fields are repository-level GitHub metadata, not a legal or file-level audit. Import labels them operator-supplied. The local runtime network adapter has not been tested against the live API; the source metadata was obtained through the development connector separately.

The owner records immutable metadata snapshots with canonical digests, project scope and provenance labels. Auditor screening requires explicit license, security and relevance notes. Archived repositories and unknown/NOASSERTION licenses cannot pass this pilot. Screening is a trusted local reviewer assertion, not an automated vulnerability scan, full license analysis or installation approval. No content or external instructions are injected into a worker.

After screening, an owner can authorize a research hypothesis addressing a real observation in the same project/specialist scope. The candidate is created atomically in SkillRegistry with a link to the source and rationale; the existing benchmark, approval and rollback gates still apply.

```python
from ai_office.research import ResearchRegistry
research = ResearchRegistry(company)
# Auditor first inspects source at pinned revision and records genuine evidence.
research.screen("auditor", source_id, True, license_note=license_evidence,
                security_note=security_evidence, relevance_note=relevance_evidence)
proposal = research.hypothesize("owner", source_id, skill_id, observation_event,
                                proposed_practice, rationale)
# Freeze and run an independent SkillRegistry trial before promotion.
```

Screening and hypothesis creation use the Python API for now. No automatic generation of hypotheses, paper search, source-code analysis, automatic compatibility testing or scheduled research. Role names are not running research employees. Five regression tests authored, execution pending because full repository cloning is DNS-blocked. Future: budgeted research task queue, pinned file-level evidence, paper identifiers, independent acquisition of experiment outputs and an explicit opt-in idle scheduler with stop controls. Keep external content untrusted.

## Idle-time planning
See [research-scheduler.md](research-scheduler.md) for opt-in bounded foreground research ticks, production priority, durable inbox and public search leads. No automatic hypothesis execution or service startup.
