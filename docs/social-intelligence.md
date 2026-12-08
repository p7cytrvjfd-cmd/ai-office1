# Social Intelligence Core v0.1

Local, owner-authorized analytics imports. Not a live social-platform connector or universal scraper. Sources are project-scoped, one platform/niche/view-definition per source; rights are an explicit operator attestation (owned or licensed export), not an automated legal or platform verification. Verify actual permission and permitted purpose separately. Public availability alone is not authorization. No credentials, API connections, personal profiles, video downloads, captions or audio collected. Use opaque item keys, not personal identifiers. No model calls or publication.

Import 1–500 exact observations per batch (CLI file <=512 KB): item_key, published and observed UTC Unix seconds, views/likes/comments/shares as nonnegative cumulative integer counts or null. At least one metric required. Source cap 20 per project, 1000 items and 10000 observations per source. Atomic imports, exact replay idempotent, same timestamp conflict or changed publication identity rolls back entire batch. SHA-256 records canonical imported content and batch; not proof of platform authenticity. Data is only as reliable as the export.

Comparison uses the two latest adjacent observations for each item, from the same source. Both view counts required, gap 1 hour–7 days, latest <=7 days old, no decrease. Rank measured items within the source by exact views/hour (delta * 3600 / seconds); never mix source definitions or niches. No statistical virality prediction, audience normalization, engagement weighting or causality. More frequent imports below one hour yield unranked intervals in this pilot; no bridging missing measurements or resets. Unranked states explicit. Top 20 measured and 20 unranked per source in status and portal; all counts refer to stored items. Integrity checks verify the observations actually used.

Source expiry (1–365 days from registration) hides results and blocks imports. Explicit owner purge-expired deletes expired observation and item rows; revoke deletes immediately. No automatic purge daemon, secure physical erasure, or backup deletion guarantee; owner must schedule purge and handle backups according to permissions. Source registration and audit hashes remain. This is an authorization/retention control, not compliance certification.

```sh
python -m ai_office.social_intelligence --db office.db register --project PROJECT_ID --platform instagram --name "Owned export" --niche "Cooking" --rights owned_export --authorization-note "Permission reference" --view-definition "Cumulative views" --retention-days 30
python -m ai_office.social_intelligence --db office.db import --source SOURCE_ID --file authorized_export.json
python -m ai_office.social_intelligence --db office.db status --project PROJECT_ID
python -m ai_office.social_intelligence --db office.db purge-expired --project PROJECT_ID
```

Command Center section 08 displays actual source state, view growth, unranked reasons and measurement digests. No new web mutation controls. Example file is synthetic historical fixture, not real social analytics. Six regression tests authored; CI verification separate. Next: licensed local media registry and timestamped video analysis, then original creative pattern/brief generation with rights gates. Platform adapters remain future work.
