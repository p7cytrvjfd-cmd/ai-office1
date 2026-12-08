# Audio & Speech Intelligence v0.1

Local measurement of the first audio stream of a previously measured video, using matching SHA-256 and duration, bounded 60 s, 16 kHz mono PCM, 100 ms windows. RMS and peak dBFS, digital zero represented as null, contiguous quiet intervals at <= -40 dBFS for >=300 ms, candidate energy rise >=12 dB to at least -30 dBFS. These are heuristic energy measurements, not speech detection, beat tracking, emotion, music identification or BPM. Times are decoded audio-origin offsets, not guaranteed precise alignment with video presentation timestamps. Raw PCM is temporary, only hash and derived measurements retained. No model/network calls.

Separately import operator-produced or local ASR-export transcript JSON with exact source media SHA-256, language tag, origin, and ordered nonoverlapping timestamped segments (up to 120, <=24 KB). Explicit owner permission to store transcript and authorization reference required. Import validates structure and declared binding, not the truth of words or provenance of external ASR. No automatic speech-to-text engine is installed or called by this module. Do not send transcripts externally without separate authorization. Both records inherit source lifecycle and cascade on source purge/revocation or parent measurement removal; no physical erasure/backup guarantee. One report per kind/item, explicit removal before replacement. Source rechecked after local analysis. Local trusted FFmpeg installation required for decoding.

Command Center section 10 shows actual energy timeline, candidate rises, quiet intervals and imported transcript. No new paid execution path. CLI:

    python -m ai_office.audio_intelligence --db office.db measure --project PROJECT --source SOURCE --item ITEM --file clip.mp4 --allow-local-analysis
    python -m ai_office.audio_intelligence --db office.db import-transcript --project PROJECT --source SOURCE --item ITEM --file transcript.json --authorization-note "Permission reference" --allow-transcript-storage
    python -m ai_office.audio_intelligence --db office.db status --project PROJECT

Transcript format: {"media_sha256":"<actual hash>","language":"ru","origin":"local_asr_export","segments":[{"start_ms":0,"end_ms":1000,"text":"example"}]}. The example is illustrative, not a measured transcript. Six tests authored including optional real synthetic tone MP4; CI may skip if FFmpeg absent. Next: local ASR adapter with explicitly installed model, then reviewed cross-modal creative pattern hypotheses.
