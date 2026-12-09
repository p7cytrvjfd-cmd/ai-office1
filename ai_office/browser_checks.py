"""Run trusted browser scenarios on a workspace's frozen portal stylesheet."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess


CSS = "ai_office/portal_assets/style.css"
PROFILES = ("portal-project-focus", "portal-responsive")
ASSETS = Path(__file__).parent / "portal_assets"
DRIVER = Path(__file__).with_name("browser_driver.cjs")


def digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def planned(db, submission):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='workspace_check_plans'").fetchone():
        return None
    row = db.execute("""SELECT p.profile FROM workspace_check_plans p JOIN work_jobs w ON w.id=p.job_id
                        WHERE w.submission=?""", (submission,)).fetchone()
    return row[0] if row else None


def recorded(db, task, submission, profile):
    from .container_checks import PROFILE

    actor = "container-runner" if profile == PROFILE else "browser-runner"
    row = db.execute("""SELECT payload FROM events WHERE task_id=? AND actor=?
        AND kind='workspace.check_recorded' AND json_extract(payload,'$.submission')=?
        AND json_extract(payload,'$.check')=? ORDER BY seq DESC LIMIT 1""", (task, actor, submission, profile)).fetchone()
    if not row:
        return None
    detail = json.loads(row[0])
    if digest(detail["report"]) != detail["report_sha256"]:
        raise ValueError("Damaged verification report")
    return detail


def measure(inputs):
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Browser verification requires Node.js")
    # Only the trusted driver needs the module path. Keep provider credentials out of both processes.
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
        "PROGRAMFILES", "PROGRAMFILES(X86)", "TEMP", "TMP", "TMPDIR", "PLAYWRIGHT_BROWSERS_PATH",
        "AI_OFFICE_PLAYWRIGHT", "AI_OFFICE_BROWSER_CHANNEL", "DISPLAY", "XDG_RUNTIME_DIR"}}
    try:
        proc = subprocess.run([node, str(DRIVER.resolve())], input=json.dumps(inputs).encode(), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=50)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Browser verification exceeded 50 seconds") from None
    if proc.returncode:
        raise RuntimeError("Browser verification unavailable: " + proc.stderr.decode(errors="replace")[:500])
    report = json.loads(proc.stdout)
    if len(proc.stdout) > 14000 or report.get("profile") != inputs["profile"] or report.get("widths") != [1440, 390]:
        raise ValueError("Incomplete browser report")
    if not isinstance(report.get("failures"), list) or len(report.get("measurements", [])) != 2:
        raise ValueError("Incomplete browser measurements")
    return report


def run_check(company, task, submission, profile):
    if profile not in PROFILES:
        raise ValueError("Unknown browser check")
    with company._transaction():
        current = company.task(task)
        if current["state"] != "review" or current["evidence"] != submission:
            raise ValueError("Select the current workspace version under review")
        prior = recorded(company.db, task, submission, profile)
        if prior:
            return prior
        artifact = json.loads(company._verified_artifact(task, submission)["content"])
        if not company.db.execute("SELECT 1 FROM sqlite_master WHERE name='workspace_jobs'").fetchone():
            raise ValueError("Select a submitted workspace job")
        row = company.db.execute("""SELECT s.snapshot FROM workspace_jobs s JOIN work_jobs w ON w.id=s.job_id
            WHERE w.task_id=? AND w.submission=? AND w.status='submitted'""", (task, submission)).fetchone()
        if not row or artifact.get("kind") != "workspace_changes":
            raise ValueError("Select a submitted workspace job")
        files = artifact["files"]
        if len(files) != 1 or files[0]["path"] != CSS:
            raise ValueError("This profile supports only a change to the portal stylesheet")
        file = files[0]
        baseline = json.loads(row[0])[CSS]
        if digest(baseline) != file["base_sha256"] or digest(file["content"]) != file["sha256"]:
            raise ValueError("Workspace CSS hash mismatch")
    html = (ASSETS / "index.html").read_bytes().decode("utf-8")
    report = measure({"html": html, "baseline": baseline, "candidate": file["content"], "profile": profile})
    report.update(html_sha256=digest(html), base_sha256=file["base_sha256"], candidate_sha256=file["sha256"],
                  driver_sha256=sha256(DRIVER.read_bytes()).hexdigest())
    body = json.dumps(report, ensure_ascii=False)
    detail = {"submission": submission, "check": profile, "origin": "browser-runner",
              "outcome": "failed" if report["failures"] else "passed", "report": body, "report_sha256": digest(body)}
    with company._transaction():
        current = company.task(task)
        if current["state"] != "review" or current["evidence"] != submission:
            raise ValueError("Browser result belongs to a superseded review")
        prior = recorded(company.db, task, submission, profile)
        if prior:
            return prior
        company._event(task, "browser-runner", "workspace.check_recorded", detail)
    return detail
