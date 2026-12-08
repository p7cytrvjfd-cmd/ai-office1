# Native render pilot

This is a separate, explicitly invoked local Blender adapter, not yet wired to production jobs, the owner portal or approval records. Blender 4.x and ffprobe are required; ffmpeg is required for the offline media fixture test. Use trusted local binaries. Temporary workspaces and fixed argv are not OS-level isolation; do not expose this CLI to untrusted remote users or enable autonomous calls until execution permissions, resource quotas, sandboxing, artifact provenance and approval binding are implemented.

From the repository root:

```sh
python -m ai_office.native_render --scene examples/ordo_scene.json --output ordo-pilot.mp4 --allow-render
python -m unittest discover -s tests -p test_native_render.py -v
```

If Blender is not on PATH, provide --blender with its executable path. The fixed Blender script builds only cubes, spheres and cylinders with bounded geometry parameters, matte materials, three lights, camera movement and object rotation. The operator supplies declarative JSON, not executable code. Maximum 15 seconds, 24 primitives, 960x540 at 24 fps; CPU Cycles, 8 samples, H.264, no audio. Output is a new file only, at most 64 MiB, and includes scene/output SHA-256 and probed metadata. FFprobe validates metadata, not every decoded frame or aesthetic quality. The one-second example limits the first real test's cost. These are pilot defaults, not final ORDO presentation specifications.

Verification: four isolated local tests passed (validation, preexisting output, simulated timeout and real FFmpeg-generated fixture inspected with FFprobe). Python compilation succeeded. Blender is not installed in that environment and GitHub cannot be cloned there; no real Blender render or complete repository regression run has been executed. The gray FFmpeg fixture is not a Blender output. Next: run the example on an actual Blender installation, verify decode, introduce an approved structured scene stage, durable render job and external binary artifact store, then integrate independent QA. Do not call Seedance or paid providers implicitly.

A supervised queue pilot now wraps this adapter; see [render-queue.md](render-queue.md). The standalone invocation remains available. Automatic batch execution remains pending.
