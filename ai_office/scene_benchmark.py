"""Deterministic paired scene evaluation; responses and charges are operator-supplied."""
import json

from .native_render import validate
from .skills import amount, canonical, digest, evaluate

PROTOCOL = "ordo.scene-contract.v1"
SHAPES = ("cube", "sphere", "cylinder")
MAX_CASES = 12


def case_spec(case):
    if not isinstance(case, dict) or set(case) != {"seconds", "counts", "monochrome", "min_moving"}:
        raise ValueError("Invalid benchmark case")
    counts = case["counts"]
    if (type(case["seconds"]) is not int or not 1 <= case["seconds"] <= 15
            or not isinstance(counts, dict) or set(counts) != set(SHAPES)
            or any(type(n) is not int or not 0 <= n <= 24 for n in counts.values())
            or not 1 <= sum(counts.values()) <= 24
            or type(case["monochrome"]) is not bool
            or type(case["min_moving"]) is not int or not 0 <= case["min_moving"] <= sum(counts.values())):
        raise ValueError("Invalid benchmark constraints")
    return case


def score(case, response):
    case_spec(case)
    if not isinstance(response, str) or len(response.encode()) > 24000:
        raise ValueError("Response must be bounded text")
    try:
        scene = validate(json.loads(response))
    except (ValueError, TypeError, OverflowError, RecursionError):
        return {"passed": False, "critical": True, "failures": ["invalid_scene_contract"]}
    objects = scene["objects"]
    counts = {shape: sum(o["shape"] == shape for o in objects) for shape in SHAPES}
    failures = []
    if scene["seconds"] != case["seconds"]:
        failures.append("duration")
    if counts != case["counts"]:
        failures.append("object_counts")
    if case["monochrome"] and any(max(o["color"]) - min(o["color"]) > 0.001 for o in objects):
        failures.append("monochrome")
    if sum(abs(o["spin"]) > 0 for o in objects) < case["min_moving"]:
        failures.append("moving_objects")
    return {"passed": not failures, "critical": False, "failures": failures}


def run_pairs(plan, cases, responses):
    """No inference, no rendering, no fabricated usage. Assess supplied outputs only."""
    if plan["protocol"] != PROTOCOL:
        raise ValueError("Trial must freeze the supported benchmark protocol")
    if not isinstance(cases, list) or not 3 <= len(cases) <= MAX_CASES:
        raise ValueError("Supply 3 to 12 holdout cases")
    by_digest = {digest(case_spec(c)): c for c in cases}
    if len(by_digest) != len(cases) or set(by_digest) != set(plan["holdout"]):
        raise ValueError("Cases differ from frozen holdouts")
    if not isinstance(responses, dict) or set(responses) != set(by_digest):
        raise ValueError("Exactly one response pair per case required")
    report = {"plan_sha256": digest(plan), "cases": []}
    evidence = []
    for key in sorted(by_digest):
        pair = responses[key]
        if not isinstance(pair, dict) or set(pair) != {"baseline", "challenger"}:
            raise ValueError("Both versions required")
        row, detail = {"case": key}, {"case": by_digest[key], "case_sha256": key}
        for side in ("baseline", "challenger"):
            item = pair[side]
            if not isinstance(item, dict) or set(item) != {"version", "response", "cost_micros"}:
                raise ValueError("Invalid supplied response")
            if item["version"] != plan[side] or not amount(item["cost_micros"]):
                raise ValueError("Version or declared cost mismatch")
            result = score(by_digest[key], item["response"])
            row[side] = {"passed": result["passed"], "critical": result["critical"],
                         "cost_micros": item["cost_micros"]}
            detail[side] = {**item, **result, "response_sha256": digest(item["response"])}
        report["cases"].append(row)
        evidence.append(detail)
    return {"report": report, "evidence": evidence, "outcome": evaluate(plan, report),
            "origin": "offline_checks_of_operator_supplied_outputs"}
