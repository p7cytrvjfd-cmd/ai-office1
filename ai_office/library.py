"""Bundled reference metadata and original, role-scoped AI Office practices."""
import json
from pathlib import Path


def catalog():
    path = Path(__file__).with_name("intelligence_library") / "registry.json"
    return json.loads(path.read_text(encoding="utf-8"))


def council_practices():
    return {
        "dev-ceo": {"id": "engineering.failure-check.v1", "origin": "AI Office",
                    "practice": "Trace one realistic failure through the proposed system. Name the state that "
                    "must survive it, a minimal reproduction with ordinary inputs, and a measurable pass condition. "
                    "Compare the cost of that guarantee against the alternative."},
        "design-ceo": {"id": "design.task-walkthrough.v1", "origin": "AI Office",
                       "practice": "Walk through one user's task under the deciding constraint. Specify what the "
                       "user sees, what can be mistaken for success, and a keyboard or recovery path. Describe "
                       "one observation in a prototype that would make you change the design."},
    }
