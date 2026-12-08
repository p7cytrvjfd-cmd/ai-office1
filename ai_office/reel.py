"""A bounded footage editor and separate visual review using the Company OS ledger."""
import argparse
from contextlib import closing
from decimal import Decimal
from hashlib import file_digest
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .core import CompanyOS
from .gateway import configured_gateway, GatewayError, Request


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def ffmpeg(exe, *args, check=True):
    return subprocess.run([exe, "-hide_banner", "-nostdin", *map(str, args)],
                          capture_output=True, timeout=120, check=check)


def probe(exe, path):
    log = ffmpeg(exe, "-i", path, check=False).stderr.decode(errors="replace")
    match = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", log)
    if not match or "Video:" not in log:
        raise ValueError("Footage must contain a timed video stream")
    h, m, s = map(float, match.groups())
    return 3600 * h + 60 * m + s, log


def sample(exe, path, seconds):
    times = [round(seconds * (i + 0.5) / 8, 2) for i in range(8)]
    frames = tuple(ffmpeg(exe, "-loglevel", "error", "-ss", t, "-i", path,
                         "-vf", "scale=360:360:force_original_aspect_ratio=decrease",
                         "-frames:v", 1, "-q:v", 5, "-f", "image2pipe", "-c:v", "mjpeg", "-").stdout
                   for t in times)
    return times, frames


def parse_plan(raw, seconds):
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) != {"verdict", "reason", "cuts"}:
        raise ValueError("Invalid edit plan")
    why, cuts = data["reason"], data["cuts"]
    if not isinstance(why, str) or not why.strip() or len(why) > 1500 or not isinstance(cuts, list):
        raise ValueError("Explain the edit or missing footage")
    if data["verdict"] == "reshoot" and not cuts:
        return data
    if data["verdict"] != "edit" or not 1 <= len(cuts) <= 5:
        raise ValueError("Select edit or reshoot")
    total = 0
    for cut in cuts:
        if not isinstance(cut, list) or len(cut) != 2 or any(type(n) is not int for n in cut):
            raise ValueError("Cuts are pairs of integer milliseconds")
        start, end = cut
        if not 0 <= start < end <= seconds * 1000 or end - start < 500:
            raise ValueError("Cut lies outside usable footage")
        total += end - start
    if not 2500 <= total <= 18000:
        raise ValueError("Total edit duration must be 2.5 to 18 seconds")
    return data


def render(exe, source, output, cuts):
    # Only validated integers enter the fixed filter graph. The model cannot provide shell text.
    scale = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1"
    streams = [f"[0:v]trim=start={a/1000}:end={b/1000},setpts=PTS-STARTPTS,{scale}[v{i}]"
               for i, (a, b) in enumerate(cuts)]
    concat = "".join(f"[v{i}]" for i in range(len(cuts))) + f"concat=n={len(cuts)}:v=1:a=0[out]"
    ffmpeg(exe, "-loglevel", "error", "-n", "-i", source, "-filter_complex", ";".join(streams + [concat]),
           "-map", "[out]", "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           output)
    duration, metadata = probe(exe, output)
    if "1080x1920" not in metadata or abs(duration - sum(b-a for a, b in cuts)/1000) > 0.15:
        raise ValueError("Rendered dimensions or duration do not match plan")
    ffmpeg(exe, "-loglevel", "error", "-xerror", "-i", output, "-f", "null", "-")
    return duration


def registered_take(company, task, submission, source_hash):
    if task["state"] != "revision" or task["evidence"] != submission:
        raise ValueError("The independent reviewer must return the selected submission for revision")
    db = company.db
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='reel_shoot_plans'").fetchone()
    record = db.execute("""SELECT result FROM reel_shoot_plans
        WHERE task_id=? AND submission=? AND status='complete'""", (task["id"], submission)).fetchone() if exists else None
    if not record:
        raise ValueError("The selected submission requires a completed shot plan")
    take = next((e["payload"] for e in company.events(task["id"])
                 if e["kind"] == "reel.take_registered" and e["payload"]["submission"] == submission
                 and e["payload"]["sha256"] == source_hash), None)
    if take is None:
        raise ValueError("Video bytes do not match a take registered for this submission")
    return {"take": take, "shot_plan": json.loads(record["result"])["plan"]}


def run(company, task_id, exe, source, folder, budget, *, revision_of=None):
    # Snapshot local input so validation, model samples and the renderer all read the same bytes.
    with TemporaryDirectory(prefix="reel-", dir=folder) as scratch:
        snapshot = Path(scratch) / "take.mp4"
        shutil.copyfile(source, snapshot)
        return edit_snapshot(company, task_id, exe, snapshot, folder, budget, revision_of)


def edit_snapshot(company, task_id, exe, source, folder, budget, revision_of):
    task = company.task(task_id)
    if task["assignee"] != "designer" or task["state"] not in {"queued", "revision"}:
        raise ValueError("Select a queued or returned design task")
    if not Decimal("0.08") <= budget <= Decimal("0.20"):
        raise ValueError("Two calls reserve USD 0.04 each; authorize USD 0.08 to 0.20")
    seconds, _ = probe(exe, source)
    if not 2.5 <= seconds <= 60:
        raise ValueError("Use one video between 2.5 and 60 seconds")
    source_hash = digest(source)
    if task["state"] == "revision" and revision_of is None and any(
        e["kind"] == "reel.shoot_planned" and e["payload"]["submission"] == task["evidence"]
        for e in company.events(task_id)
    ):
        raise ValueError("Select a registered take with --revision-of")
    handoff = registered_take(company, task, revision_of, source_hash) if revision_of is not None else None
    times, frames = sample(exe, source, seconds)
    client = configured_gateway("openrouter")
    client.provider.options = {"provider": {"allow_fallbacks": False, "require_parameters": True,
                                           "max_price": {"prompt": 2, "completion": 8}}}
    company.start("designer", task_id, revision_of=revision_of)
    attempt = uuid4().hex
    if handoff:
        company._event(task_id, "designer", "reel.take_used", {
            "run": attempt, "submission": revision_of, "sha256": source_hash})
    calls = []

    def ask(actor, model, instructions, text, images):
        # At these price ceilings, eight low-detail frames and 512 output tokens fit the reservation.
        if (len(calls)+1) * Decimal("0.04") > budget:
            raise GatewayError("Authorized budget reached")
        company._event(task_id, actor, "reel.model_requested", {
            "run": attempt, "model": model, "reserved_usd": 0.04, "frames": len(images)})
        calls.append(None)
        reply = client.complete(Request(model, instructions, text, 512, images))
        calls[-1] = reply.cost_usd
        company._event(task_id, actor, "reel.model_replied", {
            "run": attempt, "model": reply.model, "reported_usd": reply.cost_usd,
            "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens})
        return reply.text

    brief = {"goal": task["goal"], "source_duration_s": seconds, "frame_times_s": times}
    if handoff:
        brief["shot_plan"] = handoff["shot_plan"]
    text = json.dumps(brief, ensure_ascii=False)
    try:
        raw = ask("designer", "openai/gpt-4.1-mini",
                  "You edit a vertical Reel. The numbered-order stills are samples from the same footage, not a "
                  "continuous preview. Edit only if a concrete product action in the brief is supported by the "
                  "frames. A title or rotating render does not demonstrate the action. If the key shot cannot "
                  "be confirmed, specify exactly what to film, from where and for how long. "
                  'Reply in Russian as raw JSON: {"verdict":"edit or reshoot","reason":"...","cuts":[[start_ms,end_ms]]}. '
                  "Use zero cuts for reshoot. Each edit cut is 500ms or longer and total is 2.5 to 18 seconds.",
                  text, frames)
        plan = parse_plan(raw, seconds)
        proof = None
        audit_text = json.dumps({"goal": task["goal"], "source_frame_times_s": times}, ensure_ascii=False)
        audit_frames = frames
        if plan["verdict"] == "edit":
            output = folder / (attempt + ".mp4")
            duration = render(exe, source, output, plan["cuts"])
            times, audit_frames = sample(exe, output, duration)
            audit_text = json.dumps({"goal": task["goal"], "rendered_frame_times_s": times}, ensure_ascii=False)
            proof = {"file": output.name, "sha256": digest(output), "duration_s": duration,
                     "width": 1080, "height": 1920, "decoded": True}
        finding = ask("auditor", "openai/gpt-4.1",
                      "Independently inspect the time-stamped frames. Identify what concrete action is actually "
                      "visible and cite its timestamp. If the action is not demonstrable in the frames, ask for "
                      "a concrete correction. Treat the frames as finite samples. Answer briefly in Russian.",
                      audit_text, audit_frames)
        report = {"run": attempt, "source_sha256": source_hash, "editor": "openai/gpt-4.1-mini",
                  "reviewer": "openai/gpt-4.1", "verdict_source": "advisory visual review",
                  "plan": plan, "video": proof, "audit": finding, "reported_cost_usd": calls}
        if handoff:
            report["revision_of"] = revision_of
            report["registered_take"] = handoff["take"]
        version = company.submit_artifact("designer", task_id, json.dumps(report, ensure_ascii=False).encode())
        company._event(task_id, "auditor", "reel.visual_review_recorded", {
            "submission": version, "finding": finding, "input": "rendered frames" if proof else "source frames"})
        return report
    except (GatewayError, ValueError, OSError, subprocess.SubprocessError) as exc:
        company._event(task_id, "designer", "reel.run_failed", {"run": attempt, "error": type(exc).__name__})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("db", "task", "source", "output", "ffmpeg", "budget-usd"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--allow-provider-calls", action="store_true", required=True)
    parser.add_argument("--revision-of", help="prior reshoot submission for the registered source")
    args = parser.parse_args()
    target = Path(args.output).resolve()
    target.mkdir(parents=True, exist_ok=True)
    with closing(CompanyOS(args.db)) as company:
        report = run(company, args.task, args.ffmpeg, Path(args.source).resolve(), target, Decimal(args.budget_usd),
                     revision_of=args.revision_of)
        (target / (report["run"] + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                                      encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
