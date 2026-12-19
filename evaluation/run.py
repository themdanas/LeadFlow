"""Replay recorded Groq responses through the HTTP and SQLite workflow."""
import argparse
import hashlib
import json
import sqlite3
import statistics
import time
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from app.delivery import deliver
from app.extraction import Extraction, qualify
from app.lifecycle import process_ready
from app.main import create_app
from app.prompts import PROMPTS
from app.storage import link_verified_email
from app.worker import process_pending
from evaluation.capture import MODEL, ROOT
from policy import Facts, decide

TIERS = ("Hot", "Warm", "Cold")
START = datetime(2027, 1, 1, tzinfo=UTC)


def workflow(path: Path, case: list, record: dict, version: str) -> dict:
    key, channel, message, flags, tier, route, labels = case
    expected = Facts(**dict.fromkeys(flags.split(), True))
    data = record["output"]
    parsed = Extraction.model_validate(data, context={"message": message}) if data else None
    result = qualify(message, parsed, prompt_version=version, model_version=record["model"],
                     attempts=record["attempts"], error=record["error"])
    start = time.perf_counter()
    with TestClient(create_app(path)) as http, closing(sqlite3.connect(path)) as db:
        def post(source: str) -> None:
            body = (dict(message_id=key, text=message, sender_id=key) if source == "instagram"
                    else dict(submission_id=key, message=message, email=f"{key}@example.test"))
            if key in {"I2", "I5"}:
                body.pop("email")
            response = http.post("/webhooks/" + source, json=body)
            response.raise_for_status()
            if response.json()["message"] != message:
                raise ValueError("Unexpected normalization")

        post(channel)
        if key == "D3":
            link_verified_email(path, sender_id=key, email=f"{key}@example.test")
            post("website")
        process_pending(path, lambda _: result)
        process_ready(path, now=START)
        deliver(path, now=START)
        process_ready(path, now=START + timedelta(days=1))
        deliver(path, now=START + timedelta(days=1))
        duplicate = None
        if key.startswith("D"):
            post(channel)
            if key == "D3":
                post("website")
            rerun = process_pending(path, lambda _: result)
            changed = process_ready(path, now=START + timedelta(days=1))
            extra = deliver(path, now=START + timedelta(days=1))
            counts = {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                      for t in ("leads", "events", "qualifications")}
            events = 2 if key == "D3" else 1
            sent = db.execute("SELECT count(*) FROM delivery_audit WHERE outcome='sent'").fetchone()[0]
            duplicate = dict(**counts, sent=sent, passed=(
                counts == dict(leads=1, events=events, qualifications=events)
                and rerun == (0, 0) and not changed and not any(extra.values()) and sent == 1))
        db.row_factory = sqlite3.Row
        steps = [dict(r) for r in db.execute("""
            SELECT action, classification, points, draft FROM lifecycle_steps ORDER BY rowid
        """)]
        audit = [dict(r) for r in db.execute("SELECT kind, outcome, reason FROM delivery_audit ORDER BY id")]
        status = db.execute("SELECT status FROM leads").fetchone()[0]
    local_ms = round((time.perf_counter() - start) * 1000, 1)
    facts = asdict(result.facts)
    differences = [k for k, v in asdict(expected).items() if v != facts[k]]
    tokens = record["tokens"]
    cost = (sum(i * 0.8 + o * 4 for i, o in tokens) / 1e6
            if tokens and record["model"] == MODEL else None)
    return dict(id=key, channel=channel, expected=tier, expected_route=route,
                model=record["model"], prompt=version, attempts=record["attempts"],
                signals=result.decision["signals"], reasoning=result.reasoning,
                tier=steps[0]["classification"], route=steps[0]["action"], status=status,
                facts=facts, differences=differences, confidence=result.confidence,
                value_checks={k: (data or {}).get(k) == v for k, v in labels.items()},
                steps=steps, audit=audit, duplicate=duplicate, error=record["error"],
                ms=record["ms"], local_ms=local_ms, usd=cost)


def classification_metrics(rows: list[dict]) -> dict:
    n = len(rows)
    matrix = {t: {p: sum(r["expected"] == t and r["tier"] == p for r in rows)
                  for p in TIERS} for t in TIERS}
    classes = {}
    for t in TIERS:
        support = sum(matrix[t].values())
        predicted = sum(matrix[p][t] for p in TIERS)
        classes[t] = dict(n=support, precision=matrix[t][t] / predicted if predicted else None,
                          recall=matrix[t][t] / support if support else None)
    return dict(n=n, matrix=matrix, classes=classes,
                accuracy=sum(r["tier"] == r["expected"] for r in rows) / n,
                routing=sum(r["route"] == r["expected_route"] for r in rows) / n)


def metrics(rows: list[dict]) -> dict:
    values = [ok for r in rows for ok in r["value_checks"].values()]
    duplicates = [r["duplicate"]["passed"] for r in rows if r["duplicate"]]
    n = len(rows)
    return dict(**classification_metrics(rows),
                fields={f: sum(f not in r["differences"] for r in rows) / n for f in Facts.__dataclass_fields__},
                flags=1 - sum(len(r["differences"]) for r in rows) / (n * len(Facts.__dataclass_fields__)),
                values=sum(values) / len(values) if values else None, value_count=len(values),
                duplicates=sum(duplicates), duplicate_count=len(duplicates),
                mean_ms=statistics.mean(r["ms"] for r in rows),
                mean_local_ms=statistics.mean(r["local_ms"] for r in rows),
                mean_usd=statistics.mean(r["usd"] for r in rows) if all(r["usd"] is not None for r in rows) else None,
                errors=sum(bool(r["error"]) for r in rows))


def pct(x: float | None) -> str:
    return f"{x:.1%}" if x is not None else "n/a"


def report(results: dict) -> str:
    lines = ["# Paired evaluation", "", "Each row uses the same synthetic leads. Routes are the first lifecycle action.",
             "See [method and failure analysis](../docs/EVALUATION.md) for denominators and cost assumptions.", "",
             "| Input | Tier accuracy | Hot recall | Route | Flags | Exact values | Duplicate checks | Mean API ms | Mean replay ms | USD / lead |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, item in results.items():
        m = item["metrics"]
        cost = f'{m["mean_usd"]:.6f}' if m.get("mean_usd") is not None else "n/a"
        prefix = f'| {name} | {pct(m["accuracy"])} | {pct(m["classes"]["Hot"]["recall"])} | {pct(m["routing"])} |'
        lines.append(prefix + (" — | — | — | — | — | — |" if name == "labels" else
            f' {pct(m["flags"])} | {pct(m["values"])} | {m["duplicates"]}/{m["duplicate_count"]} | {m["mean_ms"]:.0f} | {m["mean_local_ms"]:.1f} | {cost} |'))
    for name, item in results.items():
        m = item["metrics"]
        lines += ["", f"## {name}", "", "Rows are expected tiers. Columns are predicted tiers.", "",
                  "| Expected | Hot | Warm | Cold | n | Precision | Recall |", "|---|---:|---:|---:|---:|---:|---:|"]
        for t, c in m["classes"].items():
            counts = " | ".join(map(str, m["matrix"][t].values()))
            lines.append(f'| {t} | {counts} | {c["n"]} | {pct(c["precision"])} | {pct(c["recall"])} |')
        if name != "labels":
            lines += ["", f'Extraction failures {m["errors"]}. Exact-value checks {m["value_count"]}.', "",
                      " | ".join(m["fields"]), " | ".join(["---"] * len(m["fields"])),
                      " | ".join(map(pct, m["fields"].values()))]
        lines += ["", "### Disagreements", ""]
        for r in item["rows"]:
            issues = r.get("differences", []) + [k for k, ok in r.get("value_checks", {}).items() if not ok]
            if r.get("error"):
                issues.append(r["error"])
            if r.get("duplicate") and not r["duplicate"]["passed"]:
                issues.append("duplicate check")
            if issues or r["tier"] != r["expected"] or r["route"] != r["expected_route"]:
                lines.append(f'- **{r["id"]}** expected {r["expected"]} / {r["expected_route"]}, got {r["tier"]} / {r["route"]}. Check {", ".join(issues) or "policy"}.')
        if lines[-1] == "":
            lines.append("None.")
    return "\n".join(lines) + "\n"


def evaluate(cases: list, records: dict) -> dict:
    labelled = []
    for key, _, _, flags, tier, route, _ in cases:
        baseline = decide(Facts(**dict.fromkeys(flags.split(), True)))
        labelled.append(dict(id=key, expected=tier, expected_route=route,
                             tier=baseline["tier"], route=baseline["action"], points=baseline["points"]))
    results = {"labels": dict(metrics=classification_metrics(labelled), rows=labelled)}
    with TemporaryDirectory() as folder:
        for version in PROMPTS:
            rows = [workflow(Path(folder) / f"{idx}-{version}.db", case,
                             records[f"{case[0]}-{version}"], version) for idx, case in enumerate(cases)]
            results[version] = dict(metrics=metrics(rows), rows=rows)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "live.json")
    parser.add_argument("--out", type=Path, default=ROOT)
    args = parser.parse_args()
    cases = (ROOT / "cases.json").read_bytes()
    run = json.loads(args.input.read_text())
    if run["inputs"] != hashlib.sha256(cases + json.dumps(PROMPTS).encode()).hexdigest():
        parser.error("The recorded dataset or prompts differ from this checkout")
    dataset = json.loads(cases)
    missing = [f"{case[0]}-{v}" for case in dataset for v in PROMPTS
               if f"{case[0]}-{v}" not in run["responses"]]
    if missing:
        parser.error(f"Missing {len(missing)} captures. Resume evaluation.capture first.")
    results = evaluate(dataset, run["responses"])
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    (args.out / "report.md").write_text(report(results))
    print(report(results))


if __name__ == "__main__":
    main()
