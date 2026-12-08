# Competency Engine v0.1

A read-only assessment of current skill practices against owner-set targets. Not an IQ score, a general employee rating, an attribution to a particular model, or a statistical claim of training improvement. The current skill registry supports engineering and design specialists. CEO Academy remains a separate experiment path and its small holdout results are not silently merged into these scores.

Set targets per skill and exact evaluation protocol. Pass-rate targets are integer basis points (9000 = 90%); minimum sample size 3–100 is explicit. The engine considers up to ten most recent registered reports per target for which the currently active skill version participated. Baseline and challenger cases are distinguished by version identity; unpromoted challenger results do not count as the active version's performance. It checks plan/skill and approved report digests, recalculates policy outcomes, and for the native scene protocol reproduces saved offline measurements. Cases are deduplicated by digest within the assessment. Different protocols are never pooled. Corrupt reports are excluded and counted. Results may still be based on supplied rather than authenticated model outputs and declared costs. A small sample or selected recent reports may be biased; no confidence or causal improvement claim.

States: insufficient_evidence (unknown is not zero), development_gap, critical_gap (any observed critical failure), target_met, invalid_version. Critical failures are surfaced even with low sample counts. Changing active version or rolling back changes the assessment's evidence selection. No new scores are fabricated. No paid calls.

```sh
python -m ai_office.competency --db office.db target --skill SKILL_ID --protocol ordo.scene-contract.v1 --target-bp 9000 --minimum-cases 10
python -m ai_office.competency --db office.db profile --project PROJECT_ID
```

The authenticated local owner portal exposes GET /api/competency/PROJECT_ID. No new UI screen yet. The idle research scheduler checks observed failures first, then measured competency gaps, then unscreened research sources. Critical gaps rank ahead of ordinary gaps, then larger rate deficits. The inbox deduplicates a gap by skill, version, protocol, target and evidence set; it does not automatically write prompts, schedule paid experiments or change the active practice. Owner must explicitly establish a target. No target is created by default.

Five regression tests authored, not executed in the connector session. Next: real model provenance and controlled repeated evaluation, explicit employee/model/skill identity separation, executable acquisition runner, and evidence-backed training proposals.
