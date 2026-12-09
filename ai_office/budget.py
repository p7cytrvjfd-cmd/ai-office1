"""Durable project spending reservations for supervised specialist calls."""
import argparse
from contextlib import closing, nullcontext
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import json

from .core import CompanyOS
from .gateway import GatewayError, IncompleteReply

MAX_MICROS = 1_000_000_000_000


class BudgetError(GatewayError):
    pass


def micros(value):
    """Convert a reported USD charge conservatively to integer microdollars."""
    if type(value) not in (int, float, str, Decimal):
        raise ValueError("Explicit USD amount required")
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or not 0 <= amount <= Decimal(MAX_MICROS) / 1_000_000:
            raise ValueError("USD amount outside supported range")
        return int((amount * 1_000_000).to_integral_value(rounding=ROUND_CEILING))
    except (InvalidOperation, OverflowError) as exc:
        raise ValueError("Invalid USD amount") from exc


def bounded_int(value, *, positive=False):
    if type(value) is not int or not int(positive) <= value <= MAX_MICROS:
        raise ValueError("Invalid microdollar amount")
    return value


class BudgetLedger:
    """Trusted internal ledger. Estimates are not provider-enforced price ceilings."""

    def __init__(self, company):
        self.company, self.db = company, company.db
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS project_budgets(
                project_id TEXT PRIMARY KEY REFERENCES projects(id),
                limit_micros INTEGER NOT NULL CHECK(limit_micros >= 0),
                reserve_micros INTEGER NOT NULL CHECK(reserve_micros > 0));
            CREATE TABLE IF NOT EXISTS inference_reservations(
                attempt_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES project_budgets(project_id),
                task_id TEXT NOT NULL REFERENCES tasks(id),
                provider TEXT NOT NULL, model TEXT NOT NULL,
                reserved_micros INTEGER NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('reserved','uncertain','settled')),
                charged_micros INTEGER,
                reconciliation TEXT);
            CREATE INDEX IF NOT EXISTS inference_by_project
                ON inference_reservations(project_id,state);
            CREATE TABLE IF NOT EXISTS budget_events(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT NOT NULL REFERENCES projects(id),
                kind TEXT NOT NULL, payload TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        """)

    def _event(self, project, kind, payload):
        self.db.execute("INSERT INTO budget_events(project_id,kind,payload) VALUES(?,?,?)",
                        (project,kind,json.dumps(payload,allow_nan=False)))

    def _totals(self, project):
        row = self.db.execute("""
            SELECT coalesce(sum(CASE WHEN state='settled' THEN charged_micros ELSE 0 END),0) AS spent,
                   coalesce(sum(CASE WHEN state!='settled' THEN reserved_micros ELSE 0 END),0) AS held,
                   count(CASE WHEN state!='settled' THEN 1 END) AS unresolved
            FROM inference_reservations WHERE project_id=?
        """,(project,)).fetchone()
        return dict(row)

    def configure(self, actor, project, limit, reserve):
        if actor != "owner":
            raise PermissionError("Owner required")
        bounded_int(limit)
        bounded_int(reserve,positive=True)
        if reserve > limit:
            raise ValueError("Per-call reservation exceeds project limit")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            totals = self._totals(project)
            if limit < totals["spent"] + totals["held"]:
                raise BudgetError("Cannot reduce limit below recorded commitments")
            self.db.execute("""
                INSERT INTO project_budgets VALUES(?,?,?)
                ON CONFLICT(project_id) DO UPDATE SET
                limit_micros=excluded.limit_micros,reserve_micros=excluded.reserve_micros
            """,(project,limit,reserve))
            self._event(project,"budget.configured",{"limit_micros":limit,"reserve_micros":reserve})

    def reserve(self, task, attempt, provider, model):
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            project = self.company.task_project(task)
            if not project:
                raise BudgetError("Paid specialist jobs require a project")
            project = project["id"]
            # Bind to the currently running specialist claim, not an agent-supplied project.
            job = None
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='work_jobs'").fetchone():
                job = self.db.execute("SELECT task_id,status FROM work_jobs WHERE id=?",(attempt,)).fetchone()
            hypothesis = self.db.execute("""
                SELECT source_task,project_id,state,provider,model FROM hypothesis_runs WHERE id=?
            """,(attempt,)).fetchone()
            acquisition = self.db.execute("""
                SELECT a.*,c.state AS call_state FROM acquisition_calls c
                JOIN acquisition_runs a ON a.id=c.run_id WHERE c.id=?
            """,(attempt,)).fetchone()
            consultation = self.db.execute("""
                SELECT task_id,project_id,state,provider,model FROM communication_turns WHERE id=?
            """,(attempt,)).fetchone()
            semantic = self.db.execute("SELECT * FROM semantic_video_runs WHERE id=?",(attempt,)).fetchone()
            if attempt.startswith("workspace-audit:"):
                review = self.db.execute("""SELECT t.id,t.state,t.evidence,r.submission,r.status,r.model,r.provider
                    FROM workspace_reviews r JOIN submissions s ON s.id=r.submission
                    JOIN tasks t ON t.id=s.task_id WHERE r.packet_sha256=?""",
                    (attempt.removeprefix("workspace-audit:"),)).fetchone()
                if not review or tuple(review) != (task,"review",review["submission"],review["submission"],
                                                   "in_flight",model,provider):
                    raise BudgetError("Active workspace audit claim required")
            elif attempt.startswith("media-evidence-audit:"):
                review = self.db.execute("""SELECT t.id,t.state,t.evidence,r.submission,r.status,r.model
                    FROM advisory_reviews r JOIN submissions s ON s.id=r.submission
                    JOIN tasks t ON t.id=s.task_id
                    JOIN production_stages p ON p.task_id=t.id AND p.stage='concept'
                    WHERE r.submission=?""", (attempt.removeprefix("media-evidence-audit:"),)).fetchone()
                if not review or tuple(review) != (task,"review",review["submission"],review["submission"],
                                                   "in_flight",f"{provider}:{model}"):
                    raise BudgetError("Active media audit claim required")
            elif semantic:
                if consultation or acquisition or job or hypothesis or (
                    semantic["task_id"],semantic["project_id"],semantic["state"],semantic["provider"],semantic["model"]
                )!=(task,project,"running",provider,model):
                    raise BudgetError("Active semantic video claim required")
                from .semantic_video import SemanticVideo
                SemanticVideo(self.company)._check_run(semantic)
            elif consultation:
                if acquisition or job or hypothesis or tuple(consultation)!=(task,project,"running",provider,model):
                    raise BudgetError("Active consultation claim required")
            elif acquisition:
                if job or hypothesis or (acquisition["source_task"],acquisition["project_id"],acquisition["state"],
                        acquisition["call_state"],acquisition["provider"],acquisition["model"]) != (
                            task,project,"running","running",provider,model):
                    raise BudgetError("Active acquisition claim required")
                from .research_scheduler import busy
                if busy(self.db,ignore_acquisition=acquisition["id"]):
                    raise BudgetError("Production or unresolved work takes priority")
                research = self.db.execute("SELECT enabled FROM research_policies WHERE project_id=?",(project,)).fetchone()
                if not research or not research["enabled"]:
                    raise BudgetError("Research disabled")
                from .experiment_runner import _context
                _,trial_plan,_ = _context(self.company,acquisition,require_current=True)
            elif job:
                if job["task_id"] != task or job["status"] != "running" or hypothesis:
                    raise BudgetError("Active specialist claim required")
            elif not hypothesis or (hypothesis["source_task"],hypothesis["project_id"],hypothesis["state"],
                                   hypothesis["provider"],hypothesis["model"]) != (task,project,"running",provider,model):
                raise BudgetError("Active specialist or hypothesis claim required")
            else:
                from .research_scheduler import busy
                if busy(self.db,ignore_hypothesis=attempt):
                    raise BudgetError("Production or unresolved work takes priority")
            policy = self.db.execute("SELECT * FROM project_budgets WHERE project_id=?",(project,)).fetchone()
            if not policy:
                raise BudgetError("Owner has not configured a project budget")
            if self.db.execute("SELECT 1 FROM inference_reservations WHERE attempt_id=?",(attempt,)).fetchone():
                raise BudgetError("Inference attempt has already been reserved")
            totals = self._totals(project)
            if totals["unresolved"]:
                raise BudgetError("Unresolved provider call; reconcile before continuing")
            amount = policy["reserve_micros"]
            if acquisition:
                trial_spent = self.db.execute("""
                    SELECT coalesce(sum(r.charged_micros),0) FROM inference_reservations r
                    JOIN acquisition_calls c ON c.id=r.attempt_id WHERE c.run_id=? AND r.state='settled'
                """,(acquisition["id"],)).fetchone()[0]
                if trial_spent + amount > trial_plan["max_total_micros"]:
                    raise BudgetError("Experiment budget exhausted")
            if totals["spent"] + amount > policy["limit_micros"]:
                raise BudgetError("Project budget exhausted")
            self.db.execute("""
                INSERT INTO inference_reservations(
                    attempt_id,project_id,task_id,provider,model,reserved_micros,state)
                VALUES(?,?,?,?,?,?,'reserved')
            """,(attempt,project,task,provider,model,amount))
            self._event(project,"inference.reserved",{"attempt":attempt,"micros":amount,"provider":provider,"model":model})
            return amount

    def _active(self, attempt):
        row = self.db.execute("SELECT * FROM inference_reservations WHERE attempt_id=?",(attempt,)).fetchone()
        if not row or row["state"] != "reserved":
            raise BudgetError("Reservation is no longer active")
        return row

    def uncertain(self, attempt, reason):
        with self.company._transaction():
            row = self._active(attempt)
            self.db.execute("UPDATE inference_reservations SET state='uncertain' WHERE attempt_id=?",(attempt,))
            self._event(row["project_id"],"inference.uncertain",{"attempt":attempt,"reason":reason})

    def _settle(self, row, charged, note=None):
        self.db.execute("""
            UPDATE inference_reservations SET state='settled',charged_micros=?,reconciliation=?
            WHERE attempt_id=?
        """,(charged,note,row["attempt_id"]))
        self._event(row["project_id"],"inference.settled",{
            "attempt":row["attempt_id"],"charged_micros":charged,
            "reservation_exceeded":charged > row["reserved_micros"],
            "manual":note is not None,
        })

    def settle(self, attempt, charged):
        bounded_int(charged)
        with self.company._transaction():
            self._settle(self._active(attempt),charged)

    def reconcile(self, actor, attempt, charged, note, *, request_stopped):
        if actor != "owner":
            raise PermissionError("Owner required")
        if request_stopped is not True or not isinstance(note,str) or not 1 <= len(note.strip()) <= 1000:
            raise ValueError("Confirm request has stopped and record provider billing evidence")
        bounded_int(charged)
        with self.company._transaction():
            row = self.db.execute("SELECT * FROM inference_reservations WHERE attempt_id=?",(attempt,)).fetchone()
            if not row or row["state"] not in ("reserved","uncertain"):
                raise BudgetError("No unresolved reservation")
            self._settle(row,charged,note.strip())

    def status(self, actor, project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with self.company._transaction():
            policy = self.db.execute("SELECT * FROM project_budgets WHERE project_id=?",(project,)).fetchone()
            if not policy:
                raise KeyError(project)
            totals = self._totals(project)
            return {**dict(policy),**totals,
                    "available_micros":policy["limit_micros"]-totals["spent"]-totals["held"],
                    "blocked":bool(totals["unresolved"] or totals["spent"]+policy["reserve_micros"]>policy["limit_micros"]),
                    "attempts":[dict(r) for r in self.db.execute(
                        "SELECT * FROM inference_reservations WHERE project_id=? ORDER BY rowid",(project,))]}

    def complete(self, gateway, request, *, task, attempt):
        # No implicit paid retries. Validation precedes reservation.
        request.validate()
        if gateway.retries != 0:
            raise BudgetError("Budgeted calls do not permit automatic retries")
        self.reserve(task,attempt,gateway.provider_name,request.model)
        return self.complete_reserved(gateway, request, attempt)

    def complete_reserved(self, gateway, request, attempt):
        try:
            reply = gateway.complete(request)
        except IncompleteReply as exc:
            try:
                charged = micros(exc.cost_usd)
            except ValueError:
                self.uncertain(attempt, "IncompleteReply:" + exc.reason)
            else:
                self.settle(attempt, charged)
            raise
        except Exception as exc:
            self.uncertain(attempt,type(exc).__name__)
            raise
        try:
            charged = micros(reply.cost_usd)
        except ValueError:
            self.uncertain(attempt,"MissingOrInvalidCost")
        else:
            self.settle(attempt,charged)
        return reply


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub = parser.add_subparsers(dest="command",required=True)
    config = sub.add_parser("configure")
    config.add_argument("--project",required=True)
    config.add_argument("--limit-usd",required=True)
    config.add_argument("--reserve-usd",required=True)
    status = sub.add_parser("status")
    status.add_argument("--project",required=True)
    reconcile = sub.add_parser("reconcile")
    reconcile.add_argument("--attempt",required=True)
    reconcile.add_argument("--charged-usd",required=True)
    reconcile.add_argument("--note",required=True)
    reconcile.add_argument("--request-stopped",action="store_true",required=True)
    args = parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        ledger = BudgetLedger(company)
        if args.command == "configure":
            ledger.configure("owner",args.project,micros(args.limit_usd),micros(args.reserve_usd))
        elif args.command == "reconcile":
            ledger.reconcile("owner",args.attempt,micros(args.charged_usd),args.note,
                             request_stopped=args.request_stopped)
            print(json.dumps({"reconciled":args.attempt}))
            return
        print(json.dumps(ledger.status("owner",args.project),indent=2))


if __name__ == "__main__":
    main()
