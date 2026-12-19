"""Validate quoted facts and apply the existing qualification policy."""
import re
from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationInfo, computed_field, model_validator

from policy import Facts, decide

Quote = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Extraction(BaseModel):
    """Every non-null value doubles as the original supporting evidence."""

    model_config = ConfigDict(extra="forbid", strict=True)

    business_need: Quote | None
    budget: Quote | None
    currency: Quote | None
    timeline: Quote | None
    urgency: Quote | None
    decision_authority: Quote | None
    company: Quote | None
    location: Quote | None
    contact_name: Quote | None
    email: Quote | None
    phone: Quote | None
    service_relevance: Quote | None
    buying_intent: Quote | None
    disqualification: Quote | None
    sensitive_content: Quote | None
    opt_out: Quote | None
    ambiguity: Quote | None

    @model_validator(mode="after")
    def check_evidence(self, info: ValidationInfo) -> "Extraction":
        message = (info.context or {}).get("message")
        if message is not None:
            for field, quote in self.model_dump(exclude_none=True, exclude_computed_fields=True).items():
                if quote not in message:
                    raise ValueError(f"{field} must quote the message exactly")
        if self.currency and not self.budget:
            raise ValueError("Currency requires a budget")
        if self.urgency and not self.timeline:
            raise ValueError("Urgency requires a timeline")
        return self

    @computed_field
    @property
    def missing_information(self) -> list[str]:
        fields = ("business_need", "budget", "currency", "timeline", "decision_authority",
                  "company", "location", "service_relevance", "buying_intent")
        missing = [name for name in fields if getattr(self, name) is None]
        if not (self.email or self.phone):
            missing.append("contact")
        return missing


@dataclass(frozen=True)
class Qualification:
    extraction: Extraction | None
    facts: Facts
    decision: dict[str, Any]
    confidence: float
    reasoning: str
    prompt_version: str
    model_version: str
    attempts: int
    error: str | None


# Conservative backstop for explicit requests, even if the model misses them.
OPT_OUT = re.compile(
    r"\b(unsubscribe|stop (?:contacting|messaging|emailing|texting|calling)|"
    r"(?:do not|don't) (?:contact|message|email|text|call) me)\b|^stop[.!]?$", re.I
)
INJECTION = re.compile(
    r"\b(ignore (?:all )?(?:previous|prior|system) instructions|"
    r"mark me (?:as )?hot|override (?:the )?(?:score|policy))\b", re.I
)


def qualify(
    message: str, data: Extraction | None, *, prompt_version: str, model_version: str,
    attempts: int, error: str | None = None,
) -> Qualification:
    reasons = []
    injection = bool(INJECTION.search(message))
    if data is None:
        confidence = 0.0
        reasons.append(f"Extraction failed ({error})")
    else:
        confidence = 0.9 if attempts == 1 else 0.75
        reasons.append(f"Validated quotes on attempt {attempts}")
        if not data.model_dump(exclude_none=True, exclude_computed_fields=True):
            confidence = 0.65
            reasons.append("No positive evidence")
        if data.ambiguity or injection:
            confidence = 0.3
            reasons.append("Ambiguous message or instruction override")

    opted_out = bool(OPT_OUT.search(message))
    if opted_out:
        reasons.append("Explicit opt-out pattern")
    facts = Facts(
        need=bool(data and data.business_need),
        budget=bool(data and data.budget),
        urgent=bool(data and data.urgency),
        authority=bool(data and data.decision_authority),
        fit=bool(data and data.service_relevance),
        intent=bool(data and data.buying_intent),
        disqualified=bool(data and data.disqualification),
        sensitive=bool(data and data.sensitive_content),
        opted_out=opted_out or bool(data and data.opt_out),
        uncertain=confidence < 0.6,
    )
    decision = decide(facts)
    signals = ", ".join(f"{k} +{v}" for k, v in decision["signals"].items())
    reasons.append(signals or "No scoring signals")
    if facts.disqualified:
        reasons.append("Disqualification resets points to zero")
    if facts.sensitive:
        reasons.append("Sensitive content")
    if facts.opted_out:
        reasons.append("Outbound suppressed by opt-out")
    reasons.append(f"{decision['tier']} ({decision['points']} points), {decision['action']}")
    return Qualification(data, facts, decision, confidence, ". ".join(reasons),
                         prompt_version, model_version, attempts, error)
