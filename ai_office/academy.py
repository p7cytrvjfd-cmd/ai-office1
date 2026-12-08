"""A bounded GEPA experiment on one CEO practice. Local trusted operator interface."""
import argparse
from contextlib import closing
from decimal import Decimal
import json

from .core import CompanyOS
from .council import CEOS, Position, position_request
from .decision import Brief, position_response_format
from .evaluate import CONDITIONS, EXPECTED, GOAL, case_brief
from .gateway import GatewayError, Request, configured_gateway
from .library import council_practices


MODEL = "openai/gpt-4.1-mini"
TRAIN = [{"goal": GOAL, "brief": case_brief(case), "expected": EXPECTED[case],
          "deciding": "deployment"} for case in CONDITIONS]
HOLDOUT = [
    {"goal": "Choose a release procedure for a reporting service.",
     "brief": {"facts": {"team": "Two maintainers.", "contract": "Mixed schema versions would corrupt reports. "
                         "An approved maintenance window is available."},
               "options": {"rolling": "Replace instances one by one with both schemas live.",
                           "cutover": "Pause writes, migrate and switch all instances together."}},
     "expected": "cutover", "deciding": "contract"},
    {"goal": "Choose a confirmation interaction for a warehouse scanner.",
     "brief": {"facts": {"operator": "Operators wear gloves.", "environment": "A silent work area prohibits "
                         "audio feedback; operators can see the high-contrast display."},
               "options": {"tone": "Confirm exclusively by a tone.", "label": "Show a persistent text receipt."}},
     "expected": "label", "deciding": "environment"},
]


def prepare(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS academy_runs(
            task_id TEXT PRIMARY KEY REFERENCES tasks(id), actor TEXT NOT NULL, base TEXT NOT NULL,
            submission TEXT, candidate TEXT, eligible INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS academy_calls(
            seq INTEGER PRIMARY KEY, task_id TEXT REFERENCES academy_runs(task_id),
            reserved REAL NOT NULL, charged REAL);
        CREATE TABLE IF NOT EXISTS active_practices(
            actor TEXT PRIMARY KEY, version TEXT NOT NULL, practice TEXT NOT NULL);
    """)


class RunGateway:
    def __init__(self, db, task, budget):
        self.db, self.task, self.budget = db, task, budget
        self.clients = {name: configured_gateway("openrouter", response_format=fmt)
                        for name, fmt in (("task", position_response_format()), ("reflection", None))}
        for client in self.clients.values():
            client.provider.options = {**client.provider.options, "provider": {
                "allow_fallbacks": False, "require_parameters": True,
                "max_price": {"prompt": 0.5, "completion": 2}}}

    def complete(self, kind, req):
        req.validate()
        # UTF-8 bytes bound text tokens; allow extra room for the schema and chat framing.
        reserve = (Decimal(len((req.prompt + req.system).encode()) + 2048) / 2
                   + 2 * req.max_tokens) / 1000000
        rows = self.db.execute("SELECT coalesce(charged,reserved) FROM academy_calls WHERE task_id=?",
                               (self.task,)).fetchall()
        if len(rows) >= 20 or sum(Decimal(str(r[0])) for r in rows) + reserve > self.budget:
            raise GatewayError("Experiment budget exhausted")
        seq = self.db.execute("INSERT INTO academy_calls(task_id,reserved) VALUES(?,?)",
                              (self.task, float(reserve))).lastrowid
        reply = self.clients[kind].complete(req)
        if isinstance(reply.cost_usd, (int, float)) and 0 <= reply.cost_usd <= float(reserve):
            self.db.execute("UPDATE academy_calls SET charged=? WHERE seq=?", (reply.cost_usd, seq))
        return reply


def train(company, actor, budget):
    from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig

    if actor not in CEOS or not Decimal("0") < budget <= Decimal("0.20"):
        raise ValueError("Choose a CEO and a positive USD limit up to 0.20")
    db = company.db
    prepare(db)
    base = council_practices(db)[actor]
    assignee = "engineer" if actor == "dev-ceo" else "designer"
    task = company.create_task("owner", "Evaluate a GEPA practice for " + actor, assignee, require_artifact=True)
    company.start(assignee, task)
    db.execute("INSERT INTO academy_runs(task_id,actor,base) VALUES(?,?,?)", (task, actor, json.dumps(base)))
    client = RunGateway(db, task, budget)
    seed = base["practice"]
    tested = []

    def evaluate(candidate, example):
        if not isinstance(candidate, str) or not 0 < len(candidate.strip().encode()) <= 3000:
            return 0.0, {"feedback": "Supply one concise employee practice under 3000 bytes."}
        brief = Brief.parse(example["brief"])
        req = position_request(actor, MODEL, example["goal"], brief, {**base, "practice": candidate})
        reply = client.complete("task", req)
        try:
            position = Position.parse(reply.text, brief)
        except GatewayError:
            return 0.0, {"feedback": "Decision failed local schema or fact/option validation."}
        d = position.decision
        score = (int(d["choice"] == example["expected"]) + int(d["fact_id"] == example["deciding"])) / 2
        if position.accepts_pair:
            score = 0.0
        return score, {"observed": d, "expected_option": example["expected"], "critical_fact": example["deciding"]}

    def training_metric(candidate, example):
        score, evidence = evaluate(candidate, example)
        if candidate != seed and candidate not in tested and 0 < len(candidate.strip().encode()) <= 3000:
            tested.append(candidate)
        return score, evidence

    def reflect(prompt):
        prompt = prompt if isinstance(prompt, str) else json.dumps(prompt, ensure_ascii=False)
        req = Request(MODEL, "Improve only the short CEO practice. Preserve role boundaries. "
                      "Return the replacement within triple backticks.", prompt, 500)
        return client.complete("reflection", req).text

    config = GEPAConfig(engine=EngineConfig(max_candidate_proposals=1, max_metric_calls=8,
                        parallel=False, cache_evaluation=True, use_cloudpickle=False),
                        reflection=ReflectionConfig(reflection_lm=reflect, reflection_minibatch_size=1))
    result = optimize_anything(seed_candidate=seed, evaluator=training_metric, dataset=TRAIN, valset=TRAIN,
                               objective="Improve bounded decisions without memorizing example choices.", config=config)
    selected = result.best_candidate
    # Keep a rejected challenger for analysis, even when GEPA ranks the baseline first.
    candidate = selected if selected != seed else next(iter(tested), None)
    if not candidate:
        raise ValueError("No distinct candidate was evaluated; inspect the run before retrying")
    comparisons = []
    for case in HOLDOUT:
        baseline_score, baseline_feedback = evaluate(seed, case)
        candidate_score, candidate_feedback = evaluate(candidate, case)
        comparisons.append(dict(goal=case["goal"], baseline=baseline_score, candidate=candidate_score,
                                baseline_feedback=baseline_feedback, candidate_feedback=candidate_feedback))
    eligible = (selected == candidate and all(r["candidate"] >= r["baseline"] for r in comparisons)
                and any(r["candidate"] > r["baseline"] for r in comparisons))
    report = {"optimizer": "gepa==0.1.4", "actor": actor, "model": MODEL, "base": base, "candidate": candidate,
              "gepa_selected_candidate": selected == candidate, "holdout": comparisons, "eligible": eligible}
    submission = company.submit_artifact(assignee, task, json.dumps(report, ensure_ascii=False).encode())
    db.execute("UPDATE academy_runs SET submission=?,candidate=?,eligible=? WHERE task_id=?",
               (submission, candidate, int(eligible), task))
    return task, report


def activate(company, caller, task):
    if caller != "owner":
        raise PermissionError("Owner required")
    with company._transaction():
        db = company.db
        r = db.execute("SELECT * FROM academy_runs WHERE task_id=?", (task,)).fetchone()
        t = company.task(task)
        if (not r or not r["eligible"] or t["state"] != "completed" or t["evidence"] != r["submission"]):
            raise ValueError("Approved, improved evidence required")
        report = json.loads(company.read_artifact(caller, task, r["submission"]))
        if report["candidate"] != r["candidate"] or council_practices(db)[r["actor"]] != json.loads(r["base"]):
            raise ValueError("Candidate or baseline changed")
        db.execute("INSERT OR REPLACE INTO active_practices VALUES(?,?,?)", (r["actor"], task, r["candidate"]))
        company._event(task, caller, "practice.activated", {"actor": r["actor"]})


def rollback(company, caller, actor):
    if caller != "owner":
        raise PermissionError("Owner required")
    with company._transaction():
        row = company.db.execute("SELECT version FROM active_practices WHERE actor=?", (actor,)).fetchone()
        if row:
            company.db.execute("DELETE FROM active_practices WHERE actor=?", (actor,))
            company._event(row[0], caller, "practice.restored_builtin", {"actor": actor})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True)
    actions = parser.add_subparsers(dest="command", required=True)
    experiment = actions.add_parser("train")
    experiment.add_argument("--actor", choices=CEOS, required=True)
    experiment.add_argument("--budget-usd", type=Decimal, required=True)
    experiment.add_argument("--allow-provider-calls", required=True, action="store_true")
    actions.add_parser("activate").add_argument("--task", required=True)
    actions.add_parser("rollback").add_argument("--actor", required=True, choices=CEOS)
    args = parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        prepare(company.db)
        if args.command == "train":
            task, report = train(company, args.actor, args.budget_usd)
            print(json.dumps({"task": task, **report}, indent=2))
        elif args.command == "activate":
            activate(company, "owner", args.task)
        else:
            rollback(company, "owner", args.actor)


if __name__ == "__main__":
    main()
