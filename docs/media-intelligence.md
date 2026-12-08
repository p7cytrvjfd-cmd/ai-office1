# Media Intelligence — proposed architecture

Not implemented. Design a separate research/production pipeline for niche-specific short-form video, connected to existing batch production, independent audit and learning. Do not claim universal platform access. For each platform adapter, require documented authorization, allowed purpose, license and retention policy; deny unsupported data collection. Start with owned/licensed videos, approved analytics exports and authorized trend providers. Instagram API discovery has limitations; TikTok Research API is for eligible approved research rather than unrestricted commercial harvesting; Telegram API terms restrict AI use of collected data. Review applicable terms and permissions before adding each integration. No credential scraping or bypass of access limits.

Pipeline: collect authorized metadata with source and timestamp; compare view growth only where repeated comparable observations exist; deduplicate and cluster niche topics; analyze licensed media with sampled frames, transcription and audio timing; identify abstract hook/structure/editing patterns; generate original brand-specific ideas, not near-copies of other creators' expressions, voices or likenesses; send approved briefs into batch concept/script/storyboard/render; require rights, similarity and quality review before publication; measure own authorized account analytics; test creative hypotheses on comparable cohorts and register evidence. Unknown metrics remain unknown. Do not optimize only for raw views or claim causality from correlations. Publication is an explicit separate gate.

Pilot: one niche, one authorized source, 10–20 references, three original variations, then compare own performance. Expand adapter by adapter to Instagram, TikTok, YouTube and permitted Telegram workflows. No external platform access, ingestion or publishing is enabled by this document.

Official references checked 2026-12-09:
- https://developers.facebook.com/docs/graph-api/overview/rate-limiting/
- https://developers.tiktok.com/products/research-api/
- https://core.telegram.org/api/terms

## First implemented layer
Social Intelligence Core v0.1 accepts local authorized analytics exports and calculates source-local view growth. See [social-intelligence.md](social-intelligence.md). All other stages and platform adapters remain proposed.
