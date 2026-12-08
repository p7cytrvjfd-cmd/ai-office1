# Video Understanding Engine v0.1

Local signal measurement, not semantic understanding. Analyze a regular MP4/MOV file up to 64 MiB and 0.5–60 seconds, one moving video stream, bounded dimensions. Fixed local MOV demuxer, disabled external data references, file-only protocol, no network, no shell, no model. Use trusted/licensed inputs and current FFmpeg build; these limits are not an OS sandbox for malicious media. Temporary snapshot guarantees input bytes used for probe and measurements match recorded SHA-256. No original file, sampled pixels or PCM retained in SQLite.

4 Hz grayscale frames at 64x36: mean luma, normalized mean absolute pixel change, candidate transition if change >=0.25. Candidate timestamp is quantized at 250 ms, may miss short cuts, misclassify motion/flashes and does not prove actual shot boundaries. First 3 seconds are summarized numerically, not scored as a hook. 8 kHz mono PCM RMS in half-second windows: dBFS, exact digital silence null. Audio time starts at decoded audio origin; no precise A/V alignment guarantee. No speech recognition, objects, OCR, beat detection or interpretation. No claim of why a clip is popular.

Requires existing social source/item in the same project plus explicit separate owned_media/licensed_media authorization reference. Source's statistics permission does not automatically authorize analysis. Registry records report and media SHA-256, rights, and creation time, rechecks active source at commit. One report per item, 100 per source; explicit remove allows fresh measurement. Source expiry hides data; source revoke or explicit expiry purge cascades to measurement rows. Owner attestation, not verified platform or legal permission. No secure deletion or backup guarantee.

```sh
python -m ai_office.video_understanding --db office.db measure --project PROJECT_ID --source SOURCE_ID --item ITEM_KEY --file local.mp4 --rights owned_media --authorization-note "Permission reference" --allow-local-analysis
python -m ai_office.video_understanding --db office.db status --project PROJECT_ID
```

Command Center section 09 shows actual timeline traces, transition candidates, opening window, metadata and evidence hashes. Explicit refresh only. CLI local execution; no external inference. Tests include signal fixtures, authorization and lifecycle, and an actual synthesized four-second black-to-white MP4 with sine audio decoded by FFmpeg. CI ensures media binaries are present (may install distro package; no paid calls). Browser rendering and semantic analysis remain future work.
