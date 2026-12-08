"""Supervised, offline experiment submission and reproducible evidence."""
import argparse
from contextlib import closing
import json
from pathlib import Path

from .scene_benchmark import PROTOCOL, run_pairs
from .skills import SkillRegistry, canonical, digest


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS scene_experiments(
            trial_id TEXT PRIMARY KEY REFERENCES skill_trials(id),
            task_id TEXT NOT NULL REFERENCES tasks(id),
            submission TEXT NOT NULL UNIQUE REFERENCES submissions(id),
            evidence TEXT NOT NULL,
            evidence_sha256 TEXT NOT NULL
        );
    """)


def submit(company, actor, trial_id, cases, responses):
    with company._transaction():
        return _submit(company,actor,trial_id,cases,responses)


def _submit(company,actor,trial_id,cases,responses,*,acquired=False):
    if actor!="owner":
        raise PermissionError("Owner must authorize experiment")
    registry=SkillRegistry(company)
    acquisition=company.db.execute("SELECT state FROM acquisition_runs WHERE trial_id=?",(trial_id,)).fetchone()
    if acquisition and (not acquired or acquisition["state"]!="completed"):
        raise ValueError("Acquisition trial cannot use operator-supplied replacement responses")
    if acquired and not acquisition:
        raise ValueError("Acquisition evidence required")
    row, plan = registry._trial(trial_id)
    skill = registry._skill(row["skill_id"])
    if skill["generation"] != row["generation"] or skill["active_version"] != row["baseline"]:
        raise ValueError("Trial is stale")
    if row["report_submission"] is not None or company.db.execute(
            "SELECT 1 FROM scene_experiments WHERE trial_id=?", (trial_id,)).fetchone():
        raise ValueError("Experiment already submitted")
    if skill["specialist"] != "engineer":
        raise ValueError("Scene contract benchmark is limited to engineering")
    result = run_pairs(plan, cases, responses)
    if acquired:
        from .experiment_runner import verify_acquisition
        verify_acquisition(company,trial_id,result)
    evidence = canonical(result)
    if len(evidence.encode()) > 900000:
        raise ValueError("Experiment evidence exceeds local limit")
    task = company._create_task("owner", "Offline scene benchmark report", skill["specialist"],
                                require_artifact=True, project_id=skill["project_id"])
    company._start(skill["specialist"], task)
    submission = company._store_artifact(skill["specialist"], task, canonical(result["report"]).encode())
    company.db.execute("INSERT INTO scene_experiments VALUES(?,?,?,?,?)",
                       (trial_id, task, submission, evidence, digest(result)))
    company._event(task, "owner", "experiment.measured",
                   {"trial": trial_id, "submission": submission, "evidence_sha256": digest(result),
                    "origin": result["origin"]})
    return {"task": task, "submission": submission, "trial": trial_id, **result["outcome"]}


def verify(company, trial_id, task, submission, report):
    """Recompute checks from saved evidence before accepting a native-protocol trial."""
    row = company.db.execute("SELECT * FROM scene_experiments WHERE trial_id=?", (trial_id,)).fetchone()
    if not row or row["task_id"] != task or row["submission"] != submission:
        raise ValueError("Native protocol requires the exact experiment submission")
    result = json.loads(row["evidence"])
    if digest(result) != row["evidence_sha256"] or result["report"] != report:
        raise ValueError("Experiment evidence changed")
    _, plan = SkillRegistry(company)._trial(trial_id)
    cases = [entry["case"] for entry in result["evidence"]]
    pairs = {entry["case_sha256"]: {
        side: {k: entry[side][k] for k in ("version", "response", "cost_micros")}
        for side in ("baseline", "challenger")} for entry in result["evidence"]}
    if run_pairs(plan, cases, pairs) != result:
        raise ValueError("Experiment cannot be reproduced")
    from .experiment_runner import verify_acquisition
    verify_acquisition(company,trial_id,result)
    return result


def read_json(path, limit):
    with Path(path).open("rb") as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Input exceeds limit")
    return json.loads(raw)


def main():
    from .core import CompanyOS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("submit")
    run.add_argument("--trial", required=True)
    run.add_argument("--cases", required=True)
    run.add_argument("--responses", required=True)
    show = sub.add_parser("evidence")
    show.add_argument("--trial", required=True)
    args = parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        if args.command == "submit":
            result = submit(company, "owner", args.trial, read_json(args.cases, 32000),
                            read_json(args.responses, 900000))
        else:
            row = company.db.execute("SELECT * FROM scene_experiments WHERE trial_id=?", (args.trial,)).fetchone()
            if not row:
                raise KeyError(args.trial)
            report = json.loads(company.read_artifact("owner", row["task_id"], row["submission"]))
            result = verify(company, args.trial, row["task_id"], row["submission"], report)
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
