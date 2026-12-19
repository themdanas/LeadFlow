"""Capture paired live Groq extractions. Never load labels into the prompt."""
import argparse
import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

from app.groq_extractor import configured_client, extract
from app.prompts import PROMPTS

ROOT = Path(__file__).parent
MODEL = "qwen/qwen3.8-27b"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "live.json")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    cases = (ROOT / "cases.json").read_bytes()
    model = os.getenv("GROQ_MODEL") or MODEL
    run = {"model": model, "started": datetime.now(UTC).isoformat(), "responses": {},
           "inputs": hashlib.sha256(cases + json.dumps(PROMPTS).encode()).hexdigest()}
    if args.output.exists():
        if not args.resume:
            parser.error("Use a new --output path or --resume to finish an interrupted run")
        saved = json.loads(args.output.read_text())
        if saved["inputs"] != run["inputs"] or saved["model"] != model:
            parser.error("Dataset, prompts or model changed")
        run = saved
    with configured_client() as client:
        for index, (key, _, message, *_) in enumerate(json.loads(cases)):
            for version in (["v1", "v2"] if index % 2 == 0 else ["v2", "v1"]):
                name = f"{key}-{version}"
                if name in run["responses"]:
                    continue
                for retry in range(4):
                    usage = []
                    start = time.perf_counter()
                    result = extract(client, message, model=model, version=version,
                                     usage=lambda i, o: usage.append([i, o]))
                    elapsed = round((time.perf_counter() - start) * 1000)
                    print(name, elapsed, result.error or result.decision["tier"], flush=True)
                    if result.error != "RateLimitError" or retry == 3:
                        break
                    time.sleep(60)
                if result.error in {"RateLimitError", "AuthenticationError", "bad_request", "connection"}:
                    raise SystemExit("Provider unavailable. Resume after resolving the error.")
                run["responses"][name] = {
                    "output": result.extraction.model_dump(exclude_computed_fields=True)
                    if result.extraction else None,
                    "attempts": result.attempts, "error": result.error, "model": result.model_version,
                    "ms": elapsed, "tokens": usage,
                }
                temp = args.output.with_suffix(".tmp")
                temp.write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n")
                temp.replace(args.output)
                time.sleep(9)


if __name__ == "__main__":
    main()
