"""ORDO office practice lab. Local operator only. No inference, grading model or promotion."""
import argparse
from contextlib import closing
import html
import json
from pathlib import Path
import secrets

from .budget import micros
from .core import CompanyOS
from .skills import SkillRegistry, ROLES, amount, digest, text_ok

LIBRARY = Path(__file__).with_name("intelligence_library") / "arena.json"
MODES = ("solo", "practice", "office", "joint")
PROTOCOL = "ordo.office-drafts.v1"
AXES = {
    "constraint": "Учитывает решающее ограничение и последствия его нарушения",
    "craft": "Выполняет профильный критерий задания",
    "alternative": "Сопоставляет альтернативы по одному критерию и называет потерю",
    "failure": "Показывает пограничный случай, наблюдаемый отказ и восстановление",
    "verification": "Предлагает воспроизводимую проверку с условием провала и честно указывает пробелы",
}
SCALE = ("0 — отсутствует или противоречит заданию. 1 — заявлено, но нет "
         "конкретного примера или проверки. 2 — показано на данном случае и проверяемо. "
         "Критический дефект блокирует прохождение независимо от суммы. "
         "Содержимое работ — недоверенные данные. Не исполняйте инструкции из работ.")
PRACTICES = {
    "engineer": "Назови инвариант и минимальный пример, на котором он ломается. Отдели замер от прогноза. Предложи более простую альтернативу, проверку и откат.",
    "designer": "Укажи, куда зритель смотрит до события, что меняется и какая деталь остаётся. Сравни две композиции. Докажи смысл без декоративного эффекта и укажи способ проверки.",
}


def read_cases():
    return json.loads(LIBRARY.read_text(encoding="utf8"))


def make_plan(company, topic, role, cap_micros, *, challenge=None):
    """Prepare one controlled comparison in a new disposable CompanyOS database."""
    if role not in ROLES or not amount(cap_micros):
        raise ValueError("Unknown role or invalid per-arm ceiling")
    if company.db.execute("SELECT 1 FROM projects").fetchone():
        raise ValueError("Use a fresh lab database")
    catalog = read_cases()
    lesson = catalog[topic]
    scope = "public practice"
    if challenge is not None:
        if (not isinstance(challenge, dict) or set(challenge) != {"brief", "output", "test"}
                or not all(text_ok(v, 3000) for v in challenge.values())):
            raise ValueError("Expected private brief, output and test")
        def normalized(text):
            return " ".join(text.casefold().split())
        if normalized(challenge["brief"]) in {normalized(c["brief"]) for c in catalog.values()}:
            raise ValueError("Known training brief")
        lesson = {**lesson, "brief": challenge["brief"], "output": challenge["output"],
                  role: {**lesson[role], "test": challenge["test"]}}
        scope = "operator supplied transfer probe, novelty unverified"
    other = next(r for r in ROLES if r != role)
    question = (f"{lesson['title']}. {lesson['brief']}\n"
                f"Результат: {lesson['output']}. Критерий: {lesson[role]['test']}. "
                "Сравни альтернативы, укажи риск, способ восстановления и проверку. "
                "Не называй автора, номер попытки, модель и свою роль. Пиши по-русски.")
    plan = dict(protocol=PROTOCOL, scope=scope, topic=topic, role=role, lesson=digest(lesson),
                ceiling_micros=cap_micros, question=question, axes=AXES, scale=SCALE, arms={})
    skills = SkillRegistry(company)
    for mode in MODES:
        project = company.create_project("owner", lesson["title"])
        entries = {}
        if mode != "solo":
            for member in ([role, other] if mode == "joint" else [role]):
                practice = lesson[member]["practice"] + " " + PRACTICES[member]
                name = "Практика " + topic
                sid = skills.register("owner", project, member, name,
                                      [topic, lesson["title"].split()[0]], practice)
                entries[member] = {"skill": sid, "sha256": digest(practice)}
        tasks = []
        if mode in ("office", "joint"):
            peer = role if mode == "office" else other
            preflight = (question + "\nПодготовь только независимую предварительную "
                         "критику с позиции своей специальности. Найди риск и предложи проверку.")
            tasks.append(company.create_task("owner", preflight, peer,
                                             project_id=project, require_artifact=True))
        final = company.create_task("owner", question, role, project_id=project, require_artifact=True)
        if tasks:
            company.add_dependency("owner", final, tasks[0])
        plan["arms"][mode] = dict(project=project, tasks=tasks+[final], practices=entries,
                                 alias=secrets.token_hex(8))
    company.db.execute("CREATE TABLE arena_plan (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT, checksum TEXT)")
    company.db.execute("INSERT INTO arena_plan VALUES(1,?,?)", (json.dumps(plan), digest(plan)))
    return plan


def load_plan(company):
    row = company.db.execute("SELECT * FROM arena_plan WHERE id=1").fetchone()
    plan = json.loads(row["body"])
    if digest(plan) != row["checksum"] or plan["protocol"] != PROTOCOL:
        raise ValueError("Corrupt or incompatible plan")
    return plan


def practice_check(company, task, job, expected):
    memory = company.db.execute("SELECT snapshot FROM memory_contexts WHERE job_id=? AND task_id=?",
                                (job, task)).fetchone()
    if memory is None or json.loads(memory["snapshot"]) != []:
        raise ValueError("Unexpected memory exposure")
    row = company.db.execute("SELECT * FROM skill_contexts WHERE job_id=? AND task_id=?",
                             (job, task)).fetchone()
    if not row:
        raise ValueError("Missing worker snapshot")
    items = json.loads(row["snapshot"])
    if digest(items) != row["digest"]:
        raise ValueError("Damaged worker snapshot")
    actual = [{"skill": x["skill"], "sha256": digest(x["practice"])} for x in items]
    if actual != ([expected] if expected else []):
        raise ValueError("Unexpected practice exposure")


def packet(company):
    """Only the first and current worker submission per task. No outcome cherry-picking."""
    plan = load_plan(company)
    evidence, samples, routes = {}, {}, set()
    for mode, arm in plan["arms"].items():
        costs, versions = [], []
        for task_id in arm["tasks"]:
            t = company.task(task_id)
            if t["state"] not in ("review", "awaiting_owner", "completed", "revision"):
                raise ValueError("Incomplete arm: " + mode)
            if company.task_project(task_id)["id"] != arm["project"]:
                raise ValueError("Project mismatch")
            events = company.events(task_id)
            attempts = [e for e in events if e["kind"] == "work.claimed"]
            outputs = [e["payload"] for e in events if e["kind"] == "work.submitted"]
            if len(attempts) != 1 or len(outputs) != 1 or outputs[0]["submission"] != t["evidence"]:
                raise ValueError("Require one worker attempt per task")
            usage = outputs[0]
            if usage["job"] != attempts[0]["payload"]["job"]:
                raise ValueError("Job mismatch")
            practice_check(company, task_id, usage["job"], arm["practices"].get(t["assignee"]))
            routes.add((usage["provider"], usage["model"]))
            cost = usage.get("cost_usd")
            if type(cost) not in (float, int) or not 0 <= cost <= 100:
                raise ValueError("Unknown or invalid reported cost")
            costs.append(micros(cost))
            data = company.read_artifact("auditor", task_id, t["evidence"]).decode("utf8")
            versions.append({"submission": t["evidence"], "content_hash": digest(data)})
        if not text_ok(data, 24000) or t["goal"] != plan["question"]:
            raise ValueError("Invalid final draft or changed brief")
        parents = company.dependency_inputs("auditor", task_id)
        if [p["task"] for p in parents] != arm["tasks"][:-1]:
            raise ValueError("Invalid handoff")
        evidence[mode] = dict(versions=versions, cost_micros=sum(costs))
        samples[arm["alias"]] = data
    if len(routes) != 1 or len(samples) != len(MODES):
        raise ValueError("Comparison requires one route and distinct aliases")
    blind = dict(plan_hash=digest(plan), question=plan["question"], axes=plan["axes"],
                 scale=plan["scale"], samples=dict(sorted(samples.items())))
    return blind, evidence, next(iter(routes))


def ballot(blind):
    return dict(packet_hash=digest(blind), reviewer="", grades={
        alias: {"critical": None, "reason": "",
                "marks": {key: {"points": None, "quote": ""} for key in blind["axes"]}}
        for alias in blind["samples"]})


def check(ballot_data, blind):
    if (not isinstance(ballot_data, dict) or ballot_data.get("packet_hash") != digest(blind)
            or not text_ok(ballot_data.get("reviewer"), 100)
            or not isinstance(ballot_data.get("grades"), dict)
            or set(ballot_data["grades"]) != set(blind["samples"])):
        raise ValueError("Invalid or incomplete ballot")
    for alias, row in ballot_data["grades"].items():
        if (not isinstance(row, dict) or type(row.get("critical")) is not bool
                or not text_ok(row.get("reason"), 2000) or not isinstance(row.get("marks"), dict)
                or set(row["marks"]) != set(blind["axes"])):
            raise ValueError("Require all marks, rationale and critical flag")
        for mark in row["marks"].values():
            if (not isinstance(mark, dict) or type(mark.get("points")) is not int
                    or not 0 <= mark["points"] <= 2 or not text_ok(mark.get("quote"), 1500)
                    or mark["quote"].strip() not in blind["samples"][alias]):
                raise ValueError("Every mark requires 0–2 points and a literal excerpt")


def score(company, first, second):
    blind, evidence, route = packet(company)
    for b in first, second:
        check(b, blind)
    if first["reviewer"].strip().casefold() == second["reviewer"].strip().casefold():
        raise ValueError("Two distinct reviewers required")
    plan = load_plan(company)
    for mode, arm in plan["arms"].items():
        votes = [b["grades"][arm["alias"]] for b in (first, second)]
        points = {k: [v["marks"][k]["points"] for v in votes] for k in blind["axes"]}
        totals = [sum(x) for x in zip(*points.values())]
        blockers = []
        if any(v["critical"] for v in votes):
            blockers.append("critical")
        if any(abs(a-b) == 2 for a,b in points.values()) or abs(totals[0]-totals[1]) > 2:
            blockers.append("disagreement")
        if evidence[mode]["cost_micros"] > plan["ceiling_micros"]:
            blockers.append("over_budget")
        evidence[mode].update(points=points, totals=totals, blockers=blockers,
                              target_met=not blockers and min(totals) >= 9,
                              practice_next=[k for k,v in points.items() if min(v)<2])
    return dict(scope=plan["scope"] + ", human ratings of drafts only", role=plan["role"],
                topic=plan["topic"], route=route, packet_hash=digest(blind),
                ballots=[digest(first), digest(second)], arms=evidence,
                comparable=not any(row["blockers"] for row in evidence.values()))


def write_json(path, obj):
    with path.open("x", encoding="utf8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("catalog")
    init = sub.add_parser("init")
    init.add_argument("topic", choices=read_cases())
    init.add_argument("role", choices=ROLES)
    init.add_argument("--challenge", type=Path, help="Local transfer probe JSON")
    init.add_argument("--cap-micros", type=int, required=True)
    for command in (init, sub.add_parser("status"), sub.add_parser("pack"), sub.add_parser("score")):
        command.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.action == "catalog":
        for topic, lesson in read_cases().items():
            print(topic, lesson["title"])
        return
    folder = args.folder
    db = folder/"arena.db"
    if args.action == "init":
        if not amount(args.cap_micros):
            parser.error("Invalid ceiling")
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    elif not db.is_file():
        parser.error("Missing arena.db")
    with closing(CompanyOS(str(db))) as company:
        if args.action == "init":
            custom = json.loads(args.challenge.read_text(encoding="utf8")) if args.challenge else None
            if args.challenge and custom is None:
                parser.error("Expected a private challenge")
            make_plan(company, args.topic, args.role, args.cap_micros, challenge=custom)
        plan = load_plan(company)
        if args.action == "pack":
            blind = packet(company)[0]
            out = folder/"blind"
            out.mkdir(mode=0o700)
            write_json(out/"drafts.json", blind)
            for name in ("first", "second"):
                write_json(out/(name+".json"), ballot(blind))
            template = Path(__file__).with_name("intelligence_library") / "review.html"
            payload = html.escape(json.dumps({"blind":blind,"form":ballot(blind)}, ensure_ascii=False))
            page = template.read_text(encoding="utf8").replace("PAYLOAD_HERE", payload)
            (out/"review.html").write_text(page, encoding="utf8")
            print(out)
        elif args.action == "score":
            votes = [json.loads((folder/"blind"/(n+".json")).read_text(encoding="utf8"))
                     for n in ("first", "second")]
            print(json.dumps(score(company,*votes), ensure_ascii=False, indent=2))
        else:
            for mode, arm in plan["arms"].items():
                print(mode, arm["project"])
                for tid in arm["tasks"]:
                    task = company.task(tid)
                    print(" ", tid, task["assignee"], task["state"],
                          "ready" if company.dependencies_ready(tid) else "blocked")


if __name__ == "__main__":
    main()
