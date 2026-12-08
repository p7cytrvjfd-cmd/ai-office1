"""Loopback-only owner portal. Each process has a fresh session credential."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import sqlite3
import webbrowser

from .core import CompanyOS
from .jobs import JobQueue
from .office_graph import overview, task_graph
from .library import catalog
from .knowledge_graph import graph as knowledge_graph
from .competency import CompetencyEngine
from .learning import LearningRuntime
from .orchestrator import Orchestrator
from .command_center import snapshot as command_snapshot
from .command_control import apply as command_apply
from .budget import BudgetError
from .communication import Communication

ASSETS = Path(__file__).with_name("portal_assets")
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"),
          "/command": ("command.html", "text/html"), "/command.js": ("command.js", "text/javascript"),
          "/command.css": ("command.css", "text/css")}
ID = r"[0-9a-f]{32}"


class Portal(ThreadingHTTPServer):
    def __init__(self, db_path, port=0):
        self.database = db_path
        self.token = secrets.token_urlsafe(32)
        with closing(CompanyOS(db_path)):
            pass
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.url = "http://" + self.host


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, mime="application/json", attachment=False):
        if mime == "application/json":
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if attachment:
            self.send_header("Content-Disposition", 'attachment; filename="artifact.bin"')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.handle_route()

    def do_POST(self):
        self.handle_route()

    def handle_route(self):
        if self.headers.get("Host") != self.server.host:
            return self.send(403, {"error": "Недопустимый адрес"})
        writing = self.command == "POST"
        if not writing and self.path in STATIC:
            name, mime = STATIC[self.path]
            return self.send(200, (ASSETS / name).read_bytes(), mime + "; charset=utf-8")
        token = self.headers.get("Authorization", "").encode("utf-8")
        if not secrets.compare_digest(token, ("Bearer " + self.server.token).encode()):
            return self.send(401, {"error": "Откройте кабинет по ссылке из терминала"})
        if writing and self.headers.get("Origin") != self.server.url:
            return self.send(403, {"error": "Недопустимый источник"})
        try:
            with closing(CompanyOS(self.server.database)) as company:
                if not writing:
                    company.db.execute("BEGIN")
                    if self.path == "/api/office":
                        return self.send(200, overview(company))
                    if self.path == "/api/library":
                        return self.send(200, catalog())
                    if match := re.fullmatch("/api/knowledge/(" + ID + ")", self.path):
                        return self.send(200, knowledge_graph(company, "owner", match[1]))
                    if match := re.fullmatch("/api/competency/(" + ID + ")", self.path):
                        return self.send(200, CompetencyEngine(company).profile("owner", match[1]))
                    if match := re.fullmatch("/api/learning/(" + ID + ")", self.path):
                        return self.send(200, LearningRuntime(company).overview("owner", match[1]))
                    if match := re.fullmatch("/api/command/(" + ID + ")", self.path):
                        return self.send(200, command_snapshot(company, "owner", match[1]))
                    if match := re.fullmatch("/api/dispatch/(" + ID + ")", self.path):
                        controller=Orchestrator(company)
                        return self.send(200, {"plan":controller.plan("owner",match[1]),
                                               "history":controller.history("owner",match[1])})
                    if match := re.fullmatch("/api/task/(" + ID + ")", self.path):
                        return self.send(200, task_graph(company, match[1]))
                    if match := re.fullmatch("/api/artifact/(" + ID + ")/(" + ID + ")", self.path):
                        data = company.read_artifact("owner", match[1], match[2])
                        return self.send(200, data, "application/octet-stream", attachment=True)
                elif match := re.fullmatch("/api/command/(" + ID + ")/message", self.path):
                    data=self.json_body()
                    if not isinstance(data,dict) or set(data)!={"task","employee","message"} or not all(isinstance(v,str) for v in data.values()):
                        raise ValueError("Explicit task, employee and message required")
                    return self.send(201,{"turn":Communication(company).send("owner",match[1],data["task"],data["employee"],data["message"])})
                elif match := re.fullmatch("/api/command/(" + ID + ")/control", self.path):
                    return self.send(200, command_apply(company, "owner", match[1], self.json_body()))
                elif self.path == "/api/tasks":
                    data = self.json_body()
                    if (not isinstance(data, dict) or set(data) - {"goal", "assignee", "project"} or
                            not {"goal", "assignee"} <= set(data) or
                            not isinstance(data["goal"], str) or not 1 <= len(data["goal"].strip()) <= 2000 or
                            data["assignee"] not in ("designer", "engineer") or
                            not isinstance(data.get("project", ""), str)):
                        raise ValueError("Проверьте цель и исполнителя")
                    task = company.create_task("owner", data["goal"].strip(), data["assignee"], require_artifact=True,
                                               project_id=data.get("project") or None)
                    return self.send(201, {"id": task})
                elif self.path == "/api/projects":
                    data = self.json_body()
                    if not isinstance(data, dict) or set(data) != {"name", "brief"}:
                        raise ValueError("Проверьте поля проекта")
                    return self.send(201, {"id": company.create_project("owner", data["name"], data["brief"])})
                elif match := re.fullmatch("/api/task/(" + ID + ")/enqueue", self.path):
                    if self.json_body() != {}:
                        raise ValueError("Некорректный запрос")
                    return self.send(200, {"job": JobQueue(company).enqueue(match[1])})
                elif match := re.fullmatch("/api/job/(" + ID + ")/abandon", self.path):
                    if self.json_body() != {}:
                        raise ValueError("Некорректный запрос")
                    JobQueue(company).abandon(match[1])
                    return self.send(200, {"job": match[1]})
                elif match := re.fullmatch("/api/task/(" + ID + ")/approve", self.path):
                    if self.json_body() != {}:
                        raise ValueError("Некорректный запрос")
                    company.approve("owner", match[1])
                    return self.send(200, {"state": "completed"})
            self.send(404, {"error": "Не найдено"})
        except KeyError:
            self.send(404, {"error": "Запись не найдена"})
        except (ValueError, TypeError, RecursionError, BudgetError):
            self.send(409, {"error": "Операция отклонена. Проверьте данные и актуальное состояние задачи."})
        except sqlite3.OperationalError:
            self.send(503, {"error": "База временно недоступна"})

    def json_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if self.headers.get_content_type() != "application/json" or not 0 < length <= 16384:
            raise ValueError("Invalid body")
        return json.loads(self.rfile.read(length))


def main():
    parser = argparse.ArgumentParser(description="AI Office local owner portal")
    parser.add_argument("--db", default="office.db")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--open", action="store_true", help="open the owner's session in the default browser")
    args = parser.parse_args()
    with Portal(args.db, args.port) as server:
        url = server.url + "/#" + server.token
        print("Local owner session (private):", url, flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
