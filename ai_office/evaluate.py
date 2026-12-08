"""Paired constraint benchmark using the production CEO workflow on an isolated database."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from .core import CompanyOS
from .council import CEOS, Council
from .decision import position_response_format
from .gateway import Gateway, configured_gateway


GOAL = "Choose the first release architecture and user interaction for submitting a field inspection."
OPTIONS = {
    "server_receipt": "Submit directly. Confirm only after the server returns a receipt. No local persistence.",
    "device_queue": "Persist the inspection on the device, show pending sync, and send when connected.",
}
CONDITIONS = {
    "remote_site": "The device will spend an entire shift offline. Completed inspections must survive an app restart.",
    "shared_terminal": "The terminal is always online. Policy prohibits writing inspection data to local storage.",
}
# Evaluator-owned feasibility oracle. Never included in model context.
EXPECTED = {"remote_site": "device_queue", "shared_terminal": "server_receipt"}


def case_brief(case):
    return {"facts": {"user": "A field inspector submits one completed form at a time.",
                      "deployment": CONDITIONS[case]}, "options": dict(OPTIONS)}


def run(company, gateway, dev_model, design_model):
    council = Council(company, gateway)
    company.db.execute("CREATE TABLE evaluation_cases(name TEXT PRIMARY KEY, task_id TEXT UNIQUE REFERENCES tasks(id))")
    for case in CONDITIONS:
        task = company.create_task("owner", GOAL, "engineer")
        company.db.execute("INSERT INTO evaluation_cases VALUES(?,?)", (case, task))
        council.run(task, dev_model, design_model, brief=case_brief(case))


def score(db):
    rows = []
    for case in CONDITIONS:
        turns = db.execute("""
            SELECT t.actor,t.model,t.position FROM evaluation_cases c
            JOIN council_turns t ON t.task_id=c.task_id
            WHERE c.name=? AND t.turn<2 AND t.position IS NOT NULL
        """, (case,)).fetchall()
        positions = {r["actor"]: r for r in turns}
        for actor in CEOS:
            row = positions.get(actor)
            decision = json.loads(row["position"])["decision"] if row else None
            rows.append({"case": case, "employee": actor, "model": row["model"] if row else None,
                         "decision": decision, "expected": EXPECTED[case],
                         "feasible_choice": decision["choice"] == EXPECTED[case] if decision else None,
                         "cited_changed_fact": decision["fact_id"] == "deployment" if decision else None})
    paired = {}
    for actor in CEOS:
        own = [r for r in rows if r["employee"] == actor]
        paired[actor] = (all(r["feasible_choice"] and r["cited_changed_fact"] for r in own)
                         if all(r["decision"] for r in own) else None)
    return {"initial_positions": rows, "paired_feasibility": paired,
        "human_review": "Inspect tradeoffs, user-visible behavior and whether each proposed "
        "experiment could disprove the recommendation. Feasibility alone does not establish quality."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("cases")
    previous = sub.add_parser("score")
    previous.add_argument("--db", required=True)
    live = sub.add_parser("run")
    for name in ("db", "dev-model", "design-model"):
        live.add_argument("--" + name, required=True)
    live.add_argument("--provider", choices=("openai", "openrouter"), default="openai")
    live.add_argument("--allow-provider-calls", required=True, action="store_true")
    live.add_argument("--structured-output", action="store_true",
                      help="Require a provider that supports the CEO decision JSON schema")
    args = parser.parse_args()
    if args.action == "cases":
        print(json.dumps({c: case_brief(c) for c in CONDITIONS}, indent=2))
        return
    if args.action == "run":
        gateway = configured_gateway(args.provider,
                                     response_format=position_response_format() if args.structured_output else None)
        # A new run can never silently repeat charges on an existing evaluation.
        with open(args.db, "xb"):
            pass
        with closing(CompanyOS(args.db)) as company:
            run(company, gateway, args.dev_model, args.design_model)
    path = Path(args.db).resolve()
    if not path.is_file():
        parser.error("Select an existing evaluation database")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='evaluation_cases'").fetchone():
            parser.error("No evaluation in this database")
        print(json.dumps(score(db), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
