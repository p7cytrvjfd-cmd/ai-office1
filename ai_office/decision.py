"""Owner-supplied facts and inspectable decision records for CEO consultations."""
import json
from dataclasses import dataclass

from .gateway import GatewayError


def text(value, limit):
    return isinstance(value, str) and bool(value.strip()) and len(value.encode()) <= limit


@dataclass(frozen=True)
class Brief:
    facts: dict
    options: dict

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict) or set(data) != {"facts", "options"}:
            raise ValueError("Brief requires facts and options")
        for key, minimum in (("facts", 1), ("options", 2)):
            items = data[key]
            if (not isinstance(items, dict) or not minimum <= len(items) <= 8 or
                    not all(text(k, 64) and text(v, 1200) for k, v in items.items())):
                raise ValueError("Invalid brief entries")
        if len(json.dumps(data, ensure_ascii=False).encode()) > 6000:
            raise ValueError("Brief exceeds 6000 bytes")
        return cls(dict(data["facts"]), dict(data["options"]))

    def validate_decision(self, decision):
        fields = {"choice", "alternative", "fact_id", "tradeoff", "experiment", "failure_condition"}
        if (not isinstance(decision, dict) or set(decision) != fields or
                not all(text(v, 800) for v in decision.values()) or
                decision["choice"] not in self.options or decision["alternative"] not in self.options or
                decision["choice"] == decision["alternative"] or decision["fact_id"] not in self.facts):
            raise GatewayError("Decision must cite a supplied fact and compare distinct available options")


DECISION_INSTRUCTIONS = (
    "For your own choice include a decision object: choice and alternative (two distinct supplied "
    "option IDs), fact_id (the deciding fact ID), tradeoff (explain concretely how that fact changes "
    "the decision and what is sacrificed), experiment (a small test), failure_condition (what "
    "observable result would invalidate the choice). A choice is provisional when evidence is missing. "
    "Never present a proposed test as performed. Keep the entire record under 150 words; "
    "use one concrete sentence per text field."
)


def position_response_format():
    """Strict wire format for providers supporting constrained JSON generation."""
    def record(fields):
        return {"type": "object", "properties": fields, "required": list(fields),
                "additionalProperties": False}

    string = {"type": "string"}
    decision = record({field: string for field in
                       ("choice", "alternative", "fact_id", "tradeoff", "experiment", "failure_condition")})
    position = record({"proposal": string, "objection": string,
                       "accepts_pair": {"type": "boolean"}, "decision": decision})
    return {"type": "json_schema", "json_schema": {"name": "ceo_position", "strict": True, "schema": position}}
