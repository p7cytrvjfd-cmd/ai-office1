# Supervised Render Manager pilot

This module adds a durable local queue to the native render pilot. It accepts a current, independently reviewed and owner-approved managed JSON scene submission; a storyboard in Markdown is not a scene. Create the scene task with the existing owner workflow, submit the exact JSON and record audit/owner approval before enqueueing.

```sh
python -m ai_office.render_queue --db office.db enqueue --task TASK_ID --submission SUBMISSION_ID
python -m ai_office.render_queue --db office.db run-one --allow-render
python -m ai_office.render_queue --db office.db status --job JOB_ID
python -m ai_office.render_queue --db office.db export --job JOB_ID --output preview.mp4
python -m ai_office.render_queue --db office.db review --job JOB_ID --sha256 VIDEO_HASH --verdict accept --reason "Independent reviewer findings"
python -m ai_office.render_queue --db office.db approve --job JOB_ID --sha256 VIDEO_HASH
```

One running render per database. Queue state and successful binary artifacts are transactional in SQLite; 64 MiB per video, 256 MiB aggregate retained video payload (not total database file size). No retention/deletion policy yet. A repeat enqueue is idempotent by scene submission. Failed jobs can be explicitly retried; after an interrupted process, use recover --job JOB_ID --process-stopped only after verifying the prior renderer is no longer running. Recovery fences old claim tokens but does not terminate processes. No automatic retry or paid calls.

The worker runs the fixed native render adapter outside the transaction. Successful video metadata, scene digest and video digest are validated before committing the bytes. The metadata is supplied by the trusted local worker; it is not a proof of media validity by itself. An independent reviewer must inspect the exported video, then the operator records their verdict. The local CLI is trusted and does not independently authenticate the reviewer; it is not automated visual QA or an internet-facing service. Owner approval is a distinct state change. A rejected video is retained; a revised approved scene submission gets a new job. Never interpret the scene task's completed state as completed video production.

Not yet connected to automatic batch scene generation, portal, Seedance, FFmpeg post-production, GPU resource scheduling or remote sandbox. The first real Blender run remains pending. Five new regression tests cover lifecycle and integrity with fixtures; no claim of executed tests until the actual suite is run.
