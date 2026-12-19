"""Run pending extraction actions once, or smoke-test Groq without database writes."""
import argparse
import json
import os
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from app.extraction import Qualification
from app.groq_extractor import DEFAULT_MODEL, configured_client, extract
from app.lifecycle import process_ready
from app.prompts import PROMPTS
from app.storage import _transaction, initialize


def _claim(path: Path) -> tuple[str, str] | None:
    with _transaction(path) as db:
        row = db.execute("""
            SELECT event_id, payload FROM actions JOIN events USING (event_id)
            WHERE kind = 'extract_facts' AND status = 'pending'
            ORDER BY events.rowid LIMIT 1
        """).fetchone()
        if not row:
            return None
        event_id, payload = row
        db.execute("""UPDATE actions SET status = 'processing'
                      WHERE event_id = ? AND kind = 'extract_facts'""", (event_id,))
        return event_id, json.loads(payload)["message"]


def _finish(path: Path, event_id: str, result: Qualification) -> None:
    data = result.extraction
    extraction = data.model_dump_json() if data else None
    decision = result.decision
    with _transaction(path) as db:
        db.execute("""
            INSERT INTO qualifications (
                event_id, extraction, facts, classification, points, signals, confidence,
                reasoning, recommended_action, suppress_outbound, prompt_version,
                model_version, attempts, error, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (event_id, extraction, json.dumps(asdict(result.facts)), decision["tier"],
              decision["points"], json.dumps(decision["signals"]), result.confidence,
              result.reasoning, decision["action"], decision["suppress_outbound"],
              result.prompt_version, result.model_version, result.attempts, result.error,
              datetime.now(UTC).isoformat()))
        db.execute("""UPDATE actions SET status = ?
                      WHERE event_id = ? AND kind = 'extract_facts'""",
                   ("failed" if result.error else "completed", event_id))
        if result.error:
            db.execute("""INSERT INTO error_queue (event_id, kind, attempts, reason, created_at)
                          VALUES (?, 'extract_facts', ?, ?, ?)""",
                       (event_id, result.attempts, result.error, datetime.now(UTC).isoformat()))


def process_pending(path: Path, run: Callable[[str], Qualification]) -> tuple[int, int]:
    initialize(path)
    completed = failed = 0
    while job := _claim(path):
        event_id, message = job
        try:
            # No SQLite write lock while waiting for the provider.
            result = run(message)
            _finish(path, event_id, result)
        except Exception:
            with _transaction(path) as db:
                db.execute("""UPDATE actions SET status = 'pending' WHERE event_id = ?
                              AND kind = 'extract_facts' AND status = 'processing'""", (event_id,))
            raise
        if result.error:
            failed += 1
        else:
            completed += 1
    return completed, failed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("leadflow.sqlite3"))
    parser.add_argument("--prompt", choices=PROMPTS, default="v2")
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    model = os.getenv("GROQ_MODEL", "").strip() or DEFAULT_MODEL
    with configured_client() as client:
        def run(message: str) -> Qualification:
            return extract(client, message, model=model, version=args.prompt)

        if args.smoke:
            result = run("Please quote for a CRM integration. Budget INR 2 lakh.")
            if result.error:
                raise SystemExit(f"Groq smoke test failed: {result.error}")
            print(result.model_version, result.prompt_version, result.reasoning)
            print(result.extraction.model_dump_json(indent=2))
            return
        completed, failed = process_pending(args.database, run)
        print(f"Completed {completed}, failed {failed}")
        print(f"Processed {process_ready(args.database)} lifecycle events")
        if failed:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
