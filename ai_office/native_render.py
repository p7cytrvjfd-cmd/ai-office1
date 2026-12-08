"""Bounded local Blender rendering of declarative primitive scenes."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile


def _number(value, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError("Scene number outside permitted range")
    return value


def _vector(value, size, low, high):
    if not isinstance(value, list) or len(value) != size:
        raise ValueError("Invalid scene vector")
    return [_number(n, low, high) for n in value]


def validate(scene):
    if not isinstance(scene, dict) or set(scene) != {"seconds", "objects"}:
        raise ValueError("Expected seconds and objects only")
    seconds = scene["seconds"]
    if type(seconds) is not int or not 1 <= seconds <= 15:
        raise ValueError("Duration must be 1–15 whole seconds")
    objects = scene["objects"]
    if not isinstance(objects, list) or not 1 <= len(objects) <= 24:
        raise ValueError("Supply 1–24 primitive objects")
    for obj in objects:
        if not isinstance(obj, dict) or set(obj) != {"shape", "position", "scale", "color", "spin"}:
            raise ValueError("Invalid object fields")
        if obj["shape"] not in ("cube", "sphere", "cylinder"):
            raise ValueError("Unsupported primitive")
        _vector(obj["position"], 3, -3, 3)
        _vector(obj["scale"], 3, 0.1, 2)
        _vector(obj["color"], 3, 0, 1)
        _number(obj["spin"], -2, 2)
    return scene


def inspect_video(path, seconds, ffprobe="ffprobe"):
    result = subprocess.run([ffprobe, "-v", "error", "-show_entries",
                             "stream=codec_type,codec_name,width,height,avg_frame_rate:format=duration",
                             "-of", "json", str(path)], check=True, capture_output=True, timeout=20)
    data = json.loads(result.stdout)
    streams = [s for s in data["streams"] if s.get("codec_type") == "video"]
    if len(streams) != 1:
        raise ValueError("Expected one video stream")
    stream = streams[0]
    duration = float(data["format"]["duration"])
    if (stream.get("codec_name") != "h264" or (stream.get("width"), stream.get("height")) != (960, 540)
            or stream.get("avg_frame_rate") != "24/1" or not math.isfinite(duration)
            or abs(duration - seconds) > 0.1):
        raise ValueError("Rendered video does not match the scene contract")
    return {"duration": duration, "width": 960, "height": 540, "fps": 24, "codec": "h264"}


def render(scene, output, *, blender="blender", ffprobe="ffprobe", timeout=600):
    scene = validate(scene)
    output = Path(output).resolve()
    if output.suffix.lower() != ".mp4" or output.exists():
        raise ValueError("Select a new MP4 output path")
    if type(timeout) is not int or not 1 <= timeout <= 1800:
        raise ValueError("Invalid render timeout")
    script = Path(__file__).with_name("blender_scene.py").resolve()
    with tempfile.TemporaryDirectory(prefix="ordo-render-") as tmp:
        root = Path(tmp)
        spec, video = root / "scene.json", root / "render.mp4"
        encoded = json.dumps(scene, sort_keys=True, allow_nan=False).encode()
        spec.write_bytes(encoded)
        subprocess.run([blender, "--background", "--factory-startup", "--disable-autoexec",
                        "--python-exit-code", "1", "--python", str(script), "--", str(spec), str(video)],
                       cwd=root, check=True, timeout=timeout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        metadata = inspect_video(video, scene["seconds"], ffprobe)
        payload = video.read_bytes() if video.stat().st_size <= 64 * 1024 * 1024 else None
        if not payload:
            raise ValueError("Render missing or exceeds 64 MiB")
        # Exclusive creation protects existing output from accidental overwrite.
        with output.open("xb") as handle:
            handle.write(payload)
        return {**metadata, "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(),
                "scene_sha256": hashlib.sha256(encoded).hexdigest(), "path": str(output)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--allow-render", action="store_true", required=True)
    args = parser.parse_args()
    with open(args.scene, "rb") as handle:
        raw = handle.read(65537)
    if len(raw) > 65536:
        raise ValueError("Scene file exceeds 64 KiB")
    print(json.dumps(render(json.loads(raw), args.output, blender=args.blender), indent=2))


if __name__ == "__main__":
    main()
