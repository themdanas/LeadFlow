"""Pure decision policy. Inputs are validated, pre-extracted facts."""
from dataclasses import dataclass, asdict

WEIGHTS = dict(need=25, budget=20, urgent=20, authority=15, fit=10, intent=10)


@dataclass(frozen=True)
class Facts:
    need: bool = False
    budget: bool = False
    urgent: bool = False
    authority: bool = False
    fit: bool = False
    intent: bool = False
    disqualified: bool = False
    sensitive: bool = False
    opted_out: bool = False
    uncertain: bool = False

    def __post_init__(self):
        for key, value in asdict(self).items():
            if type(value) is not bool:
                raise ValueError(f"{key} must be boolean")


def decide(facts: Facts, *, timed_out=False):
    signals = {k: v for k, v in WEIGHTS.items() if getattr(facts, k)}
    points = 0 if facts.disqualified else sum(signals.values())
    tier = "Cold"
    if points >= 70 and facts.fit and facts.need and facts.intent:
        tier = "Hot"
    elif points >= 35:
        tier = "Warm"

    if facts.sensitive or facts.uncertain:
        action = "review"
    elif facts.opted_out:
        action = "suppress"
    elif facts.disqualified:
        action = "park"
    elif tier == "Hot":
        action = "book"
    elif not timed_out and facts.intent and not (facts.need and facts.fit):
        action = "clarify"
    elif tier == "Warm":
        action = "follow_up"
    else:
        action = "park"

    return dict(tier=tier, points=points, signals=signals, action=action,
                suppress_outbound=facts.opted_out or action in {"review", "park"})
