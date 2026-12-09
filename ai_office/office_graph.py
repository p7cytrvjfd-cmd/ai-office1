"""Read-only projections of the Company OS ledger for the local owner console."""
import json

from .core import EMPLOYEES
from .management import MANAGERS, REPORTS_TO


OFFICES = {"development": "Разработка", "design": "Дизайн", "governance": "Независимый аудит"}
NAMES = {"owner": "Владелец", "dev-ceo": "CEO разработки", "design-ceo": "CEO дизайна",
         "engineer": "Инженер", "designer": "Дизайнер", "auditor": "Аудитор"}
EVENTS = {"task.created": "Задача поставлена", "task.started": "Работа начата",
          "task.submitted": "Результат передан", "task.reviewed": "Вердикт аудитора",
          "task.approved": "Принято владельцем", "council.requested": "Запрос позиции CEO",
          "council.position": "Позиция CEO записана", "council.failed": "Ошибка совещания",
          "audit.requested": "Запрошена оценка", "audit.reported": "Оценка получена",
          "audit.failed": "Ошибка оценки", "reel.model_requested": "Запрос по монтажу Reels",
          "reel.model_replied": "Ответ модели Reels", "reel.run_failed": "Сбой монтажа",
          "reel.visual_review_recorded": "Визуальное заключение по Reels",
          "reel.shoot_requested": "Запрос плана досъёмки", "reel.shoot_failed": "Сбой планирования съёмки",
          "reel.shoot_planned": "План досъёмки готов", "reel.take_registered": "Дубль зарегистрирован",
          "reel.take_used": "Дубль передан в монтаж", "work.queued": "Задание в очереди",
          "work.claimed": "Исполнитель взял задание", "work.submitted": "Исполнитель сдал результат",
          "work.failed": "Выполнение прервано", "work.abandoned": "Владелец остановил выполнение",
          "work.stale": "Задание устарело", "workspace.check_recorded": "Проверка файлов записана",
          "workspace.review_requested": "Аудитор получил правку и отчёты",
          "workspace.review_finished": "Аудитор оценил правку",
          "workspace.review_failed": "Сбой проверки аудитором"}


class Graph:
    def __init__(self):
        self.nodes = []
        self.edges = []

    def node(self, key, title, kind, column, data=None):
        self.nodes.append(dict(id=key, title=title, kind=kind, column=column, data=data or {}))
        return key

    def edge(self, source, target, label):
        self.edges.append(dict(source=source, target=target, label=label))

    def result(self):
        return {"nodes": self.nodes, "edges": self.edges}


def overview(company):
    g = Graph()
    g.node("owner", NAMES["owner"], "owner", 0, {"Полномочия": "Постановка задач и итоговая приёмка"})
    for office, label in OFFICES.items():
        g.node(office, label, "office", 1, {"Отдел": office})
        g.edge("owner", office, "курирует")
    for actor, person in EMPLOYEES.items():
        column = 3 if person.role == "specialist" else 2
        g.node(actor, NAMES[actor], person.role, column, {"ID": actor, "Отдел": OFFICES[person.office]})
        lead = {"engineer": "dev-ceo", "designer": "design-ceo"}.get(actor, person.office)
        g.edge(lead, actor, "руководит" if person.role == "specialist" else "роль")
    tasks = [dict(row) for row in company.db.execute("""
        SELECT t.id,t.goal,t.assignee,t.state,a.project_id FROM tasks t
        LEFT JOIN project_tasks a ON a.task_id=t.id ORDER BY t.rowid DESC""")]
    blockers = {}
    for row in company.db.execute("""
        SELECT d.task_id, t.id, t.goal FROM task_dependencies d JOIN tasks t ON t.id=d.prerequisite
        WHERE t.state!='completed' ORDER BY t.rowid"""):
        blockers.setdefault(row["task_id"], []).append({"id": row["id"], "goal": row["goal"]})
    for task in tasks:
        if task["id"] in blockers:
            task["Блокирующие задачи"] = blockers[task["id"]]
    projects = [dict(row) for row in company.db.execute("SELECT id,name FROM projects ORDER BY name,id")]
    for task in tasks:
        key = g.node("task/" + task["id"], task["goal"], "task", 4, task)
        g.edge(task["assignee"], key, "исполняет")
    grants = [dict(row) for row in company.db.execute("""
        SELECT project_id,manager,granted_by,task_limit,used,active FROM management_grants
        ORDER BY project_id,manager
    """)]
    return {**g.result(), "tasks": tasks, "projects": projects, "architecture": architecture(),
            "management_grants": grants}


def architecture():
    """Static implementation map. Runtime activity is shown only in task graphs."""
    g = Graph()
    components = [
        ("portal", "Личный кабинет", "interface", 0, "ai_office/portal.py",
         "Локальная сессия владельца. Просмотр графа, создание задачи с артефактом, итоговая приёмка."),
        ("cli-council", "Запуск совещания", "interface", 0, "ai_office.council",
         "Оператор явно задаёт обе модели и разрешает внешние запросы."),
        ("cli-audit", "Запуск оценки", "interface", 0, "ai_office.audit",
         "Оператор выбирает задачу, версию текстового артефакта и модель аудитора."),
        ("core", "Company OS", "system", 1, "ai_office/core.py",
         "Проверяет исполнителя, состояние задачи, независимый вердикт и полномочия владельца."),
        ("council", "Совет двух CEO", "system", 1, "ai_office/council.py",
         "Две независимые позиции и две рецензии по одной паре предложений. Спор передаётся на рассмотрение."),
        ("audit", "Оценка артефакта", "system", 1, "ai_office/audit.py",
         "Проверяет цитату в выбранной версии. Заключение сохраняется отдельно от вердикта аудитора."),
        ("sqlite", "Хранилище SQLite", "store", 2, "ai_office/core.py",
         "Хранит задачи, хронологию, позиции CEO, рекомендации и версии материалов. Переход и событие атомарны."),
        ("gateway", "LLM Gateway", "system", 2, "ai_office/gateway.py",
         "Проверяет модель и объём запроса, ограничивает повторные попытки и получает учёт токенов."),
        ("artifact", "Проверка SHA-256", "artifact", 2, "CompanyOS._verified_artifact",
         "Сверяет байты при чтении и положительном вердикте. При завершении проверяет также хеш из вердикта."),
        ("provider", "OpenAI Chat", "system", 3, "ai_office.gateway.OpenAIChat",
         "Внешний HTTPS-адаптер. Ключ задаётся в окружении. Наличие интеграции не означает активный запрос."),
        ("openrouter", "OpenRouter", "system", 3, "ai_office.gateway.OpenRouterChat",
         "Отдельный ключ и выбранная оператором модель. Подключается через --provider openrouter."),
        ("queue", "Очередь исполнения", "system", 1, "ai_office/jobs.py",
         "Один активный запуск на задачу. Атомарный захват, остановка и сдача версии артефакта."),
        ("worker", "Исполнитель задач", "system", 1, "ai_office/worker.py",
         "Инженер и дизайнер получают цель, бриф своего проекта и замечания. Результат передаётся аудитору."),
        ("workspace", "Рабочие файлы", "system", 2, "ai_office/workspace.py",
         "Фиксирует выбранные исходники, применяет точные правки в артефакте и сохраняет отчёт проверки для версии."),
        ("browser-runner", "Браузерные проверки", "system", 2, "ai_office/browser_checks.py",
         "Сравнивает исходные и изменённые стили кабинета на двух ширинах и прикладывает измерения к версии."),
    ]
    for key, title, kind, column, source, purpose in components:
        g.node(key, title, kind, column, {"Назначение": purpose, "Исходный код": source})
    for source, target, label in [
        ("portal","core","действия владельца"), ("cli-council","council","запускает"),
        ("cli-audit","audit","запускает"), ("core","sqlite","транзакции"), ("core","artifact","сверяет"),
        ("council","sqlite","ходы и события"), ("audit","sqlite","заключения"),
        ("council","gateway","вывод модели"), ("audit","gateway","вывод модели"),
        ("audit","artifact","чтение версии"), ("gateway","provider","HTTPS"),
        ("gateway","openrouter","HTTPS"),
        ("portal","queue","поставить или остановить"), ("worker","queue","берёт и сдаёт задание"),
        ("worker","gateway","запрос модели"), ("queue","sqlite","состояние и журнал"),
        ("workspace","queue","берёт рабочее задание"), ("workspace","gateway","запрашивает правки"),
        ("workspace","browser-runner","запускает сценарий"), ("browser-runner","sqlite","измерения для аудитора"),
    ]:
        g.edge(source, target, label)
    return g.result()


def task_graph(company, task_id):
    task = company.task(task_id)
    project = company.task_project(task_id)
    if project:
        task["project"] = project
    g = Graph()
    root = g.node("task/" + task_id, task["goal"], "task", 1, task)
    actors = {}

    def actor_node(actor):
        if actor not in actors:
            person = EMPLOYEES.get(actor)
            manager = actor in MANAGERS
            runner = {"browser-runner": "Браузерные проверки", "container-runner": "Контейнерные проверки"}.get(actor)
            actors[actor] = g.node("actor/" + actor, runner or NAMES.get(actor, actor),
                                   person.role if person else ("manager" if manager else "system" if runner else "owner"), 0, {"ID": actor})
        return actors[actor]

    g.edge(actor_node(task["assignee"]), root, "исполняет")
    tables = {r[0] for r in company.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    jobs = {}
    active = False
    if "work_jobs" in tables:
        for row in company.db.execute("SELECT id,actor,status,submission FROM work_jobs WHERE task_id=? ORDER BY seq",
                                      (task_id,)):
            key = g.node("job/" + row["id"], NAMES[row["actor"]] + " · исполнение", "job", 3, dict(row))
            jobs[row["id"]] = key
            g.edge(root, key, "исполнение")
            active |= row["status"] in {"queued", "running"}
    task["active_work"] = active
    positions = {}
    if "councils" in tables:
        meeting = company.db.execute("SELECT status,models FROM councils WHERE task_id=?", (task_id,)).fetchone()
        if meeting:
            council = g.node("council", "Совет двух CEO", "council", 1,
                             {"Статус": meeting["status"], "Модели": json.loads(meeting["models"])})
            g.edge(root, council, "обсуждение")
            brief = None
            if "council_briefs" in tables:
                record = company.db.execute("SELECT brief FROM council_briefs WHERE task_id=?", (task_id,)).fetchone()
                brief = json.loads(record[0]) if record else None
            if brief:
                for fact_id, statement in brief["facts"].items():
                    fact = g.node("fact/" + fact_id, fact_id, "fact", 4, {"Факт из задания": statement})
                    g.edge(council, fact, "условие")
            practices = {}
            if "council_practices" in tables:
                snapshot = company.db.execute("SELECT snapshot FROM council_practices WHERE task_id=?", (task_id,)).fetchone()
                practices = json.loads(snapshot[0]) if snapshot else {}
            for row in company.db.execute("SELECT * FROM council_turns WHERE task_id=? ORDER BY turn", (task_id,)):
                data = dict(row)
                if row["actor"] in practices:
                    data["Методика сотрудника"] = practices[row["actor"]]
                turn = data["turn"]
                data["position"] = json.loads(data["position"]) if data["position"] else None
                phase = "Предложение" if turn < 2 else "Рецензия"
                key = g.node(f"turn/{turn}", phase + " · " + NAMES[row["actor"]], "position", 3, data)
                positions[turn] = key
                g.edge(council, key, phase.lower())
                g.edge(actor_node(row["actor"]), key, "автор")
                if brief and data["position"] and "decision" in data["position"]:
                    decision = data["position"]["decision"]
                    data["Выбранный вариант"] = brief["options"][decision["choice"]]
                    data["Альтернатива"] = brief["options"][decision["alternative"]]
                    g.edge(key, "fact/" + decision["fact_id"], "обоснование")
                if turn >= 2:
                    for initial in (0, 1):
                        g.edge(positions[initial], key, "рассмотрено")
    artifacts = {}
    for row in company.db.execute("SELECT id,digest,length(content) AS bytes FROM submissions WHERE task_id=? ORDER BY rowid",
                                  (task_id,)):
        key = g.node("artifact/" + row["id"], f"Артефакт · версия {len(artifacts)+1}", "artifact", 3, dict(row))
        artifacts[row["id"]] = key
        g.edge(root, key, "материалы")
    if "advisory_reviews" in tables:
        for row in company.db.execute("""
            SELECT a.* FROM advisory_reviews a JOIN submissions s ON s.id=a.submission WHERE s.task_id=?
        """, (task_id,)):
            data = dict(row)
            data["finding"] = json.loads(data["finding"]) if data["finding"] else None
            key = g.node("audit/" + row["submission"], "Оценка модели", "audit", 4, data)
            g.edge(artifacts[row["submission"]], key, "основание")
    checks_by_version = {}
    previous = None
    for event in company.events(task_id):
        kind, payload = event["kind"], event["payload"]
        key = g.node(f"event/{event['seq']}", EVENTS.get(kind, kind), "event", 2, event)
        g.edge(actor_node(event["actor"]), key, "действие")
        g.edge(previous or root, key, "далее" if previous else "журнал")
        previous = key
        artifact = artifacts.get(payload.get("submission") or payload.get("evidence"))
        if artifact:
            g.edge(key, artifact, "версия")
        if kind == "workspace.check_recorded":
            checks_by_version.setdefault(payload["submission"], []).append(key)
        if kind == "workspace.review_requested":
            for check in checks_by_version.get(payload["submission"], []):
                g.edge(check, key, "отчёт для аудита")
        if kind in {"workspace.review_requested", "workspace.review_finished", "workspace.review_failed"}:
            audit = "workspace-audit/" + payload["packet_sha256"]
            if kind == "workspace.review_requested":
                g.node(audit, "Аудит правки", "audit", 4, payload)
                g.edge(artifact, audit, "передано на аудит")
            g.edge(key, audit, "проверка")
        if payload.get("job") in jobs:
            g.edge(key, jobs[payload["job"]], "выполнение")
        if kind.startswith("audit.") and "advisory_reviews" in tables and artifact:
            g.edge(key, "audit/" + payload["submission"], "оценка")
        if kind.startswith("council.") and payload.get("turn") in positions:
            g.edge(key, positions[payload["turn"]], "ход")
    return {**g.result(), "task": task}
