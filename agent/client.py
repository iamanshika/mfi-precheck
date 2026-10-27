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

from agent.cost import TokenUsage
from agent.extract_models import OUTPUT_MODELS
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


def _image_block(path: Path) -> dict:
    data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
    media_type = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    return {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}}


def _usage(raw: Any) -> TokenUsage:
    return TokenUsage(
        input_tokens=raw.input_tokens or 0,
        output_tokens=raw.output_tokens or 0,
        cache_creation_input_tokens=getattr(raw, "cache_creation_input_tokens", 0) or 0,
        cache_read_input_tokens=getattr(raw, "cache_read_input_tokens", 0) or 0,
    )


async def extract_document(
    client: anthropic.AsyncAnthropic,
    model: str,
    doc_type: DocType,
    image_path: Path,
    prompt: Prompt,
    effort: str,
) -> DocCall:
    """Never raises for API or parsing failures: they come back as DocCall.error,
    and the orchestrator treats that document's fields as unread (ESCALATE)."""
    content = [
        _image_block(image_path),
        {
            "type": "text",
            "text": f"This page is a `{doc_type.value}`. Extract these fields.\n\n{prompt.sections[doc_type]}",
        },
    ]
    start = time.perf_counter()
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
                       error=f"{type(e).__name__}: {e}")
    except ValueError as e:  # response did not validate against the output model
        return DocCall(doc_type, None, latency_s=time.perf_counter() - start,
                       error=f"invalid structured output: {e}")

    call = DocCall(
        doc_type,
        response.parsed_output,
        usage=_usage(response.usage),
        latency_s=time.perf_counter() - start,
        request_id=getattr(response, "_request_id", None),
        stop_reason=response.stop_reason,
    )
    if response.stop_reason != "end_turn" or call.output is None:
        call.output = None
        call.error = f"no usable output (stop_reason={response.stop_reason})"
    return call
