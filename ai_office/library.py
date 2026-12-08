"""Bundled reference metadata and original, role-scoped AI Office practices."""
import json
from pathlib import Path


def catalog():
    path = Path(__file__).with_name("intelligence_library") / "registry.json"
    return json.loads(path.read_text(encoding="utf-8"))


def council_practices(db=None):
    practices = {
        "dev-ceo": {"id": "engineering.failure-check.v1", "origin": "AI Office",
                    "practice": "Trace one realistic failure through the proposed system. Name the state that "
                    "must survive it, a minimal reproduction with ordinary inputs, and a measurable pass condition. "
                    "Compare the cost of that guarantee against the alternative."},
        "design-ceo": {"id": "design.task-walkthrough.v1", "origin": "AI Office",
                       "practice": "Walk through one user's task under the deciding constraint. Specify what the "
                       "user sees, what can be mistaken for success, and a keyboard or recovery path. Describe "
                       "one observation in a prototype that would make you change the design."},
    }
    practices["dev-ceo"]["verification"] = {
        "source": "obra/superpowers@3be5aad3dd2400ef23b15680969f4bcd3b6d7b8b:skills/verification-before-completion",
        "rule": "For a completion claim, identify the check that reproduces the original requirement. "
                "Inspect its fresh result and failures. Without that evidence, label it a proposed check.",
    }
    practices["design-ceo"]["browser_review"] = {
        "source": "anthropics/skills@ef740771ac901e03fbca3ce4e1c453a96010f30a:skills/webapp-testing",
        "rule": "For browser validation, first inspect the rendered state. Identify the user's control there, "
                "perform the target interaction, and capture the visible result for independent review. "
                "Until the browser has run, describe these steps as a test plan.",
    }
    if db is not None and db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='active_practices'"
    ).fetchone():
        for actor, version, practice in db.execute("SELECT actor,version,practice FROM active_practices"):
            practices[actor].update(id=version, origin="GEPA / owner-approved", practice=practice)
    return practices
