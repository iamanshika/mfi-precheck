"""One Claude vision call per scanned document, returning structured output.

The prompt lives in agent/prompts/<version>.md: everything before the first
"## <doc_type>" heading is the shared system prompt, and each section lists the
fields for that document type.
"""

from __future__ import annotations

import base64
import hashlib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import anthropic
from anthropic.lib._parse._transform import transform_schema
from pydantic import TypeAdapter, ValidationError

from agent.cost import TokenUsage
from agent.extract_models import OUTPUT_MODELS
from agent.preprocess import prepare
from agent.schemas import DocType

PROMPTS_DIR = Path(__file__).with_name("prompts")
DEFAULT_PROMPT = "extract_v1"
MAX_TOKENS = 16_000


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str  # name plus a hash of the file, so an unversioned edit shows in logs
    system: str
    sections: dict[DocType, str]


def load_prompt(name: str = DEFAULT_PROMPT) -> Prompt:
    text = (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    parts = re.split(r"^## (\w+)\s*$", text, flags=re.MULTILINE)
    system, rest = parts[0].strip(), parts[1:]
    sections = {DocType(rest[i]): rest[i + 1].strip() for i in range(0, len(rest), 2)}
    missing = set(DocType) - set(sections)
    if missing:
        raise ValueError(f"prompt {name} has no section for {sorted(missing)}")
    digest = hashlib.sha256(text.encode()).hexdigest()[:8]
    return Prompt(name=name, version=f"{name}+{digest}", system=system, sections=sections)


@dataclass
class DocCall:
    doc_type: DocType
    output: Any | None  # the parsed OUTPUT_MODELS instance, or None on failure
    usage: TokenUsage = field(default_factory=TokenUsage)
    latency_s: float = 0.0
    request_id: str | None = None
    stop_reason: str | None = None
    error: str | None = None
    deskew_deg: float | None = None  # rotation corrected before sending; None when not preprocessed


def _image_block(data: bytes, media_type: str) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                        "data": base64.standard_b64encode(data).decode("ascii")}}


def _usage(raw: Any) -> TokenUsage:
    return TokenUsage(
        input_tokens=raw.input_tokens or 0,
        output_tokens=raw.output_tokens or 0,
        cache_creation_input_tokens=getattr(raw, "cache_creation_input_tokens", 0) or 0,
        cache_read_input_tokens=getattr(raw, "cache_read_input_tokens", 0) or 0,
    )


def _content(doc_type: DocType, image_path: Path, prompt: Prompt,
             preprocess: str | None = None) -> tuple[list[dict], float | None]:
    """The user message content, and the deskew angle applied to the image."""
    data, media_type, angle = prepare(image_path, preprocess, doc_type)
    return [
        _image_block(data, media_type),
        {
            "type": "text",
            "text": f"This page is a `{doc_type.value}`. Extract these fields.\n\n{prompt.sections[doc_type]}",
        },
    ], angle


def output_schema(doc_type: DocType) -> dict:
    """The JSON schema messages.parse(output_format=...) sends, built the same way."""
    return {"type": "json_schema",
            "schema": transform_schema(TypeAdapter(OUTPUT_MODELS[doc_type]).json_schema())}


def batch_request(model: str, doc_type: DocType, image_path: Path, prompt: Prompt, effort: str,
                  preprocess: str | None = None) -> tuple[dict, float | None]:
    """The same request extract_document() makes, as Message Batches params,
    and the deskew angle applied (a batch result can't carry it back)."""
    content, angle = _content(doc_type, image_path, prompt, preprocess)
    return {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": prompt.system,
        "messages": [{"role": "user", "content": content}],
        "output_config": {"format": output_schema(doc_type), "effort": effort},
    }, angle


def build_batch_params(model: str, doc_type: DocType, image_path: Path, prompt: Prompt, effort: str,
                       preprocess: str | None = None) -> dict:
    return batch_request(model, doc_type, image_path, prompt, effort, preprocess)[0]


def parse_batch_message(doc_type: DocType, message: Any) -> DocCall:
    """A succeeded batch result, held to the same rules as a live response.
    Batch latency is queue time, so latency_s stays 0 and is never reported."""
    call = DocCall(doc_type, None, usage=_usage(message.usage),
                   request_id=getattr(message, "id", None), stop_reason=message.stop_reason)
    if message.stop_reason != "end_turn":
        call.error = f"no usable output (stop_reason={message.stop_reason})"
        return call
    text = next((b.text for b in message.content if b.type == "text"), None)
    try:
        call.output = OUTPUT_MODELS[doc_type].model_validate_json(text or "")
    except ValidationError as e:
        call.error = f"invalid structured output: {e}"
    return call


async def extract_document(
    client: anthropic.AsyncAnthropic,
    model: str,
    doc_type: DocType,
    image_path: Path,
    prompt: Prompt,
    effort: str,
    preprocess: str | None = None,
) -> DocCall:
    """Never raises for API or parsing failures: they come back as DocCall.error,
    and the orchestrator treats that document's fields as unread (ESCALATE).
    Latency includes the preprocessing, since a real file waits for it too."""
    start = time.perf_counter()
    content, angle = _content(doc_type, image_path, prompt, preprocess)
    try:
        response = await client.messages.parse(
            model=model,
            max_tokens=MAX_TOKENS,
            system=prompt.system,
            messages=[{"role": "user", "content": content}],
            output_format=OUTPUT_MODELS[doc_type],
            output_config={"effort": effort},
        )
    except anthropic.APIError as e:  # after the SDK's own retries
        return DocCall(doc_type, None, latency_s=time.perf_counter() - start,
                       error=f"{type(e).__name__}: {e}", deskew_deg=angle)
    except ValueError as e:  # response did not validate against the output model
        return DocCall(doc_type, None, latency_s=time.perf_counter() - start,
                       error=f"invalid structured output: {e}", deskew_deg=angle)

    call = DocCall(
        doc_type,
        response.parsed_output,
        usage=_usage(response.usage),
        latency_s=time.perf_counter() - start,
        request_id=getattr(response, "_request_id", None),
        stop_reason=response.stop_reason,
        deskew_deg=angle,
    )
    if response.stop_reason != "end_turn" or call.output is None:
        call.output = None
        call.error = f"no usable output (stop_reason={response.stop_reason})"
    return call
