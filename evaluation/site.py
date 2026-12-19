"""Build the public demo from synthetic results and the real policy."""
import json
import re
from itertools import product
from pathlib import Path

from policy import WEIGHTS, Facts, decide

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def build() -> dict:
    folder = ROOT / "evaluation"
    cases = json.loads((folder / "cases.json").read_text())
    runs = json.loads((folder / "results.json").read_text())
    live = json.loads((folder / "live.json").read_text())["responses"]
    fields = list(Facts.__dataclass_fields__)
    policy = {}
    for flags in product((False, True), repeat=len(fields)):
        facts = Facts(**dict(zip(fields, flags)))
        decision = decide(facts)
        code = "".join(str(int(value)) for value in flags)
        policy[code] = [decision["tier"], decision["points"], decision["action"]]
    samples = {}
    for key, source, message, *_ in cases:
        sample = {"source": source, "message": message}
        for version in ("v1", "v2"):
            row = next(item for item in runs[version]["rows"] if item["id"] == key)
            sample[version] = {k: row[k] for k in (
                "facts", "confidence", "audit", "steps", "duplicate", "status", "ms", "model")}
            sample[version]["quotes"] = live[f"{key}-{version}"]["output"] or {}
        samples[key] = sample
    return {"samples": samples, "fields": fields, "weights": WEIGHTS, "policy": policy}


def captions() -> str:
    text = (DOCS / "leadflow-demo.srt").read_text()
    return "WEBVTT\n\n" + re.sub(r"(?<=\d),(?=\d{3}\b)", ".", text)


if __name__ == "__main__":
    (DOCS / "demo.json").write_text(json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n")
    (DOCS / "leadflow-demo.vtt").write_text(captions())
