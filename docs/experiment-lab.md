# Experiment Laboratory v0.1

Offline paired scene-contract evaluator. This is a real deterministic check of supplied JSON responses, not automatic generation, a Blender render, aesthetic judgement, or proven model improvement. First protocol: ordo.scene-contract.v1. It requires an engineering skill and 3–12 holdout cases frozen in a SkillRegistry trial. Each case is a JSON object with seconds (1–15), counts (exact cube/sphere/cylinder counts totaling 1–24), monochrome (boolean), min_moving (minimum number of nonzero spin objects). Canonical case digests must exactly match the frozen holdouts. It checks the existing native scene schema, requested duration, counts, monochrome tolerance and nonzero spin parameters. Spin is a declared rotation parameter, not measured visual motion. Schema failures are critical for this protocol; other unmet constraints fail the case.

The responses JSON maps each canonical case digest to a baseline and challenger object, each with version, response (raw JSON string), and cost_micros (operator-supplied integer). The version identifier must match the frozen plan; that does not prove which model/prompt produced the response. Costs are declared, not measured by this offline checker. Maintain independently collected provenance and billing evidence. Do not use public fixture cases as private holdouts.

Freeze a trial via SkillRegistry.plan using protocol="ordo.scene-contract.v1". Then:
```sh
python -m ai_office.experiment --db office.db submit --trial TRIAL_ID --cases cases.json --responses responses.json
python -m ai_office.experiment --db office.db evidence --trial TRIAL_ID
```
The submission atomically creates a managed report task in review and stores the full paired responses, failures and digests as evidence. One experiment per trial. Reviewer must inspect real input provenance and measurements; no automatically assigned positive verdict. Normal independent auditor and owner approval are required. Use skill record-report and promote afterward. For this protocol, both operations re-run the deterministic evaluator and require the exact experiment artifact. Other protocols retain the prior external-report workflow. No paid calls, automatic training or arbitrary execution. This is not a cryptographic proof against a privileged database operator.

Verification: four isolated evaluator tests passed locally using copied dependency functions from native_render.py and skills.py, because GitHub cloning is DNS-blocked. Fixture comparison yielded one improvement and no regressions when the deliberately corrected output met the missing motion constraint. An invalid challenger failed the critical gate. These are seeded software test results, not genuine model comparison. Two integrated database tests are authored but not executed; run the full repository suite on the development machine before use.

Next: trusted acquisition runner with frozen request provenance and pre-reserved billing, independent case storage, repeated real paired inference and a no-memory/no-skill control. Then add browser verification and other protocols. Do not activate unattended optimization before these gates are validated.
