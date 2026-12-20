# Creative Learning Core — supervised production slice v0.1

Integrates a local creative-case import and a deterministic production compiler into the existing CompanyOS database, BatchProduction and RenderQueue. It does not replace Memory, SkillRegistry, LearningRuntime, CreativeIntelligence (paired campaign studies), or the existing motion pilot. No new dependencies, paid calls, deployment, automatic promotion, live vision model or cross-client sharing.

## Data boundary

Keep commercial seed files, owner feedback, source images, asset manifests, databases and render footage outside the public repository, preferably in a separate private directory. Never commit them, even on a feature branch. The generic production guidelines shipped in code are starting requirements, not evidence of improved creative performance.

The owner imports an original v1 seed JSON into an existing project's local database. The case and source guidelines are hashed, idempotent and project-scoped. An owner-reported outcome is **historical_unverified**, even if the source claims approval. Private guidance remains local; specific client requirements are not generalized, and candidates remain hypotheses. The optional local-case output is a local operator reference, never included in stored provider-facing production plans or batch task goals. Do not redirect that output into tracked files or shared logs. The CLI is a trusted local operator boundary, not a hardened multi-user API.

## First supervised mission

Use the existing project ID and local database; back it up first. Unpack the separately held owner archive outside the checkout. Use a short, neutral or explicitly disclosure-authorized brief in a local file. Commands (replace placeholders):

```sh
python -m ai_office.creative_learning --db PRIVATE_DB import-case --project PROJECT_ID --seed PRIVATE_SEED_JSON
python -m ai_office.creative_learning --db PRIVATE_DB compile --project PROJECT_ID --brief-file PRIVATE_BRIEF_FILE --family material_cinematics --family spatial_product_presentation --local-case IMPORT_ID
```

Compile returns exact plan ID and SHA-256, universal practices, and (if explicitly selected) separate local-only guidance. Four supported families: material cinematics, kinetic typography, interface choreography, spatial product presentation. A local-only review is not consent to send information outside the machine.

Only after reviewing the brief **and existing project/worker context** for external disclosure, an owner may explicitly enqueue the neutral plan. If the project cannot be disclosed to a provider, do not enqueue for external workers. Existing external inference flags and budget gates remain required.

```sh
python -m ai_office.creative_learning --db PRIVATE_DB enqueue --project PROJECT_ID --plan PLAN_ID --sha256 PLAN_SHA256 --authorize-brief-disclosure
python -m ai_office.batch --db PRIVATE_DB status --batch BATCH_ID
```

The compiler reuses the existing concept → script → storyboard dependency chain, with independent/owner approval before each next stage. Enqueue is idempotent and creates no paid calls. The primitive native scene extension is optional, not a full film generator. Supply verified source assets, styleframes and actual motion before claiming commercial quality; do not use the primitive preview as a substitute for final creative production.

## Native render review

For a render originating in a compiled production batch, a positive auditor verdict requires the exact stored video SHA, an explicit visual-inspection attestation, coverage, eight scores (0–10), eight concrete notes and critical issues. The score is weighted to 100. Proposed threshold: 85 and every score at least 7. Critical issue, missing inspection or insufficient score prevents a positive verdict. A rejected render can always be rejected without a positive rubric. A valid independent verdict only advances to owner review; no automatic approval. Existing non-compiled render workflows remain compatible. The software verifies bytes, structured evidence and actor role; it cannot verify that a human truly watched footage or that scores are objectively correct. A proxy text artifact or build log is not sufficient review.

Review JSON fields: scores, notes (same keys), coverage (describe watched timeline and seams), visual_inspected (boolean), critical_issues (array). Score dimensions and weights: source_accuracy 15, art_direction 15, composition 10, motion_continuity 20, material_spatial_quality 15, lighting_camera 10, typography 5, technical_finish 10.

```sh
python -m ai_office.render_queue --db PRIVATE_DB review --job JOB_ID --sha256 VIDEO_SHA --verdict accept --reason "Auditor's explicit rationale" --creative-review-file PRIVATE_RUBRIC_JSON
```

Then the existing owner approval command remains necessary. Fixture test ratings are synthetic and demonstrate only the control-plane gate.

## Learning and next milestone

Keep imported observations separate from observed task outcomes. Use existing evidence-linked Memory to propose/approve lessons after actual project artifacts receive review, and SkillRegistry/Experiment Lab to compare baselines and holdouts before promoting transferable practices. This slice does not automatically convert historical imports or rubric scores into active skills or change model weights. Next: controlled held-out creative evaluation and evidence-linked local capture of accepted/rejected external production artifacts; only then consider active creative practice evolution and a visual dashboard.
