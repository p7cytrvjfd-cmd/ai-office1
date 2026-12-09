"""Run the project summary contract against an exact workspace submission."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4


PROFILE = "python-project-summary"
SOURCE = "project_summary.py"
IMAGE = "docker.io/library/python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
CASES = (
    ("empty", [], {"total": 0, "completed": 0, "blocked": 0}),
    ("mixed", ["completed", "review", "blocked", "blocked"], {"total": 4, "completed": 1, "blocked": 2}),
    ("in progress", ["queued", "running"], {"total": 2, "completed": 0, "blocked": 0}),
)
BOOTSTRAP = """import io, json, sys
payload = json.load(sys.stdin)
sys.stdin = io.StringIO(json.dumps(payload["statuses"]))
exec(compile(payload["source"], "project_summary.py", "exec"), {"__name__": "__main__"})
"""


def sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def docker():
    if os.name == "nt":
        desktop = Path(os.environ["USERPROFILE"]) / "AppData/Local/Programs/DockerDesktop/resources/bin/docker.exe"
        system = Path(os.environ["ProgramFiles"]) / "Docker/Docker/resources/bin/docker.exe"
        for path in (desktop, system):
            if path.is_file():
                return [str(path), "--host", "npipe:////./pipe/dockerDesktopLinuxEngine"]
        raise RuntimeError("Docker Desktop executable unavailable")
    executable = shutil.which("docker")
    if not executable:
        raise RuntimeError("Docker executable unavailable")
    return [executable, "--host", "unix:///var/run/docker.sock"]


def run_case(cli, source, statuses):
    name = "ordo-check-" + uuid4().hex
    command = [*cli, "run", "--name", name, "--rm", "--pull=never", "--interactive",
               "--network=none", "--read-only", "--user=65534:65534",
               "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=16",
               "--memory=96m", "--memory-swap=96m", "--cpus=0.5", "--log-driver=none",
               "--entrypoint=/usr/bin/timeout",
               IMAGE, "--signal=KILL", "10s", "/usr/local/bin/python3", "-I", "-B", "-c", BOOTSTRAP]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        payload = json.dumps({"source": source, "statuses": statuses}, ensure_ascii=False).encode()
        captured = bytearray()

        def feed():
            try:
                with process.stdin:
                    process.stdin.write(payload)
            except BrokenPipeError:
                pass

        def read():
            captured.extend(process.stdout.read(4097))
            process.stdout.close()

        writer, reader = Thread(target=feed, daemon=True), Thread(target=read, daemon=True)
        writer.start()
        reader.start()
        try:
            exit_code = process.wait(timeout=12)
        except subprocess.TimeoutExpired:
            exit_code = None
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
                subprocess.run([*cli, "rm", "--force", name], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=10, check=False)
            writer.join(timeout=1)
            reader.join(timeout=1)
        if exit_code == 125:
            raise RuntimeError("Docker could not start the pinned Linux image")
        if len(captured) > 4096:
            return exit_code, "output limit exceeded", None
        if exit_code != 0:
            return exit_code, "time limit exceeded" if exit_code is None else "program exited with an error", None
        try:
            value = json.loads(captured)
        except (ValueError, RecursionError):
            return exit_code, "invalid JSON output", None
        return exit_code, None, value


def measure(source):
    cli = docker()
    checks = []
    with TemporaryDirectory(prefix="ordo-docker-") as config:
        for name, statuses, expected in CASES:
            code, error, actual = run_case([*cli, "--config", config], source, statuses)
            if error is None and (actual != expected or any(type(v) is not int for v in actual.values())):
                error = "incorrect counts"
            summary = (f"{name}: total={expected['total']}, completed={expected['completed']}, "
                       f"blocked={expected['blocked']} verified in Docker." if error is None else f"{name}: {error}.")
            checks.append({"name": name, "exit_code": code, "passed": error is None, "error": error, "summary": summary})
    return {"image": IMAGE, "source_sha256": sha(source), "bootstrap_sha256": sha(BOOTSTRAP),
            "cases_sha256": sha(json.dumps(CASES)), "checks": checks}


def run_check(company, task, submission):
    from .browser_checks import planned, recorded

    def verify():
        current = company.task(task)
        if current["state"] != "review" or current["evidence"] != submission or planned(company.db, submission) != PROFILE:
            raise ValueError("Select the current submission with this container check")
        row = company._verified_artifact(task, submission)
        return row["digest"], json.loads(row["content"])

    with company._transaction():
        artifact_sha, artifact = verify()
        existing = recorded(company.db, task, submission, PROFILE)
        if existing:
            return existing
        files = artifact.get("files", [])
        if artifact.get("kind") != "workspace_changes" or len(files) != 1 or files[0]["path"] != SOURCE:
            raise ValueError("Container profile requires a project_summary.py changeset")
        source = files[0]["content"]
        if len(source.encode()) > 32000 or sha(source) != files[0]["sha256"]:
            raise ValueError("Invalid candidate bytes")
        company.db.execute("""CREATE TABLE IF NOT EXISTS container_check_claims(
            submission TEXT PRIMARY KEY REFERENCES submissions(id), token TEXT NOT NULL, expires INTEGER NOT NULL)""")
        token = uuid4().hex
        claim = company.db.execute("""INSERT INTO container_check_claims VALUES(?,?,unixepoch()+180)
            ON CONFLICT(submission) DO UPDATE SET token=excluded.token, expires=excluded.expires
            WHERE container_check_claims.expires <= unixepoch()""", (submission, token))
        if not claim.rowcount:
            raise ValueError("A container check is already running")

    try:
        report = measure(source)
        report["artifact_sha256"] = artifact_sha
        body = json.dumps(report, sort_keys=True)
        detail = {"submission": submission, "check": PROFILE, "origin": "container-runner",
                  "outcome": "passed" if all(check["passed"] for check in report["checks"]) else "failed",
                  "report": body, "report_sha256": sha(body)}
        with company._transaction():
            owned = company.db.execute("SELECT 1 FROM container_check_claims WHERE submission=? AND token=?",
                                       (submission, token)).fetchone()
            if not owned or verify()[0] != artifact_sha:
                raise ValueError("Container result is stale")
            company._event(task, "container-runner", "workspace.check_recorded", detail)
        return detail
    finally:
        company.db.execute("DELETE FROM container_check_claims WHERE submission=? AND token=?", (submission, token))
