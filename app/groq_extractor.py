"""Bounded Groq calls. The model can only propose excerpts."""
import json
import os
from collections.abc import Callable

from groq import APIConnectionError, APIError, APITimeoutError, BadRequestError, Groq
from pydantic import ValidationError

from app.extraction import Extraction, Qualification, qualify
from app.prompts import PROMPTS

DEFAULT_MODEL = "llama-3.3-70b-versatile"
TIMEOUT_SECONDS = 12.0


def configured_client() -> Groq:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise SystemExit("Set GROQ_API_KEY before running Groq extraction.")
    return Groq(api_key=key, timeout=TIMEOUT_SECONDS, max_retries=0)


def extract(client: Groq, message: str, *, model: str, version: str = "v2",
            usage: Callable[[int, int], None] | None = None) -> Qualification:
    system = PROMPTS[version]
    error = None
    used_model = model
    data = None
    for attempt in (1, 2):
        try:
            response = client.chat.completions.create(
                model=model, temperature=0, max_completion_tokens=1500,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": json.dumps({"message": message}, ensure_ascii=False)},
                ],
            )
            if usage and response.usage:
                usage(response.usage.prompt_tokens, response.usage.completion_tokens)
            used_model = response.model or model
            content = response.choices[0].message.content if response.choices else None
            data = Extraction.model_validate_json(content or "", context={"message": message})
            error = None
            break
        except (ValidationError, BadRequestError) as exc:
            if isinstance(exc, BadRequestError) and exc.code != "json_validate_failed":
                error = "bad_request"
                break
            error = "invalid_extraction"
            # Regenerate without feeding arbitrary model output into the system role.
            system += ("\nRepair the previous invalid response. Re-extract from scratch as "
                       "one valid JSON object with every required key. Use null for unknowns. "
                       "Every string must be copied verbatim from the message.")
        except APITimeoutError:
            error = "timeout"
        except APIConnectionError:
            error = "connection"
        except APIError as exc:
            error = type(exc).__name__
            break
    return qualify(message, data, prompt_version=version, model_version=used_model,
                   attempts=attempt, error=error)
