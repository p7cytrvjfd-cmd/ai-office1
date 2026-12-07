import json

from .core import CompanyOS


def main():
    company = CompanyOS()
    try:
        task = company.create_task("dev-ceo", "Build a dashboard prototype", "engineer")
        company.start("engineer", task)
        company.submit("engineer", task, "demo-only: illustrative artifact reference")
        company.review("auditor", task, False, "Demo evidence is not a verified artifact")
        print(json.dumps({"task": company.task(task), "events": company.events(task)}, indent=2))
    finally:
        company.close()


if __name__ == "__main__":
    main()
