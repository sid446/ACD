"""
Ollama LLM client for the ACD pipeline.

Provides separate entry points for the detector/judge model (temperature 0)
and the generator model (low temperature). Supports optional JSON schema
constraints via Ollama's `format` parameter with retry on invalid JSON.
"""

from __future__ import annotations

import json
import os
import re

from dotenv import load_dotenv
from ollama import Client

load_dotenv()

DETECTOR_MODEL = os.getenv("DETECTOR_MODEL", "qwen2.5:3b")
GENERATOR_MODEL = os.getenv("GENERATOR_MODEL", "qwen2.5:7b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
DETECTOR_TEMPERATURE = 0.0
GENERATOR_TEMPERATURE = 0.2

_client: Client | None = None


def _get_client() -> Client:
    """Return a singleton Ollama client configured from environment."""
    global _client
    if _client is None:
        _client = Client(host=OLLAMA_HOST)
    return _client


def _extract_json_text(raw: str) -> str:
    """
    Strip markdown fences and surrounding whitespace from model output.

    Some models wrap JSON in ```json ... ``` blocks despite schema constraints.
    """
    text = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if fence_match:
        return fence_match.group(1).strip()
    return text


def parse_json_strict(raw: str) -> dict:
    """
    Parse model output as JSON with strict validation.

    Raises ValueError with the raw output attached when parsing fails.
    """
    cleaned = _extract_json_text(raw)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON from model.\nError: {exc}\nRaw output:\n{raw}"
        ) from exc
    if not isinstance(data, dict):
        raise ValueError(
            f"Expected JSON object, got {type(data).__name__}.\nRaw output:\n{raw}"
        )
    return data


def _chat(
    model: str,
    prompt: str,
    temperature: float,
    schema: dict | None = None,
    retry_json: bool = False,
) -> str:
    """Low-level chat call with optional schema format and JSON retry."""
    client = _get_client()
    messages = [{"role": "user", "content": prompt}]
    kwargs: dict = {
        "model": model,
        "messages": messages,
        "options": {"temperature": temperature},
    }
    if schema is not None:
        kwargs["format"] = schema

    response = client.chat(**kwargs)
    content = response.message.content or ""

    if schema is None:
        return content

    try:
        parse_json_strict(content)
        return content
    except ValueError:
        if not retry_json:
            raise

    retry_prompt = (
        f"{prompt}\n\n"
        "IMPORTANT: Your previous response was not valid JSON. "
        "Return valid JSON only. No markdown, no commentary outside the JSON object."
    )
    retry_response = client.chat(
        model=model,
        messages=[{"role": "user", "content": retry_prompt}],
        format=schema,
        options={"temperature": temperature},
    )
    retry_content = retry_response.message.content or ""
    try:
        parse_json_strict(retry_content)
        return retry_content
    except ValueError as exc:
        raise ValueError(
            f"Model returned invalid JSON after retry.\n{exc}"
        ) from exc


def call_detector(prompt: str, schema: dict | None = None) -> str:
    """
    Call the detector/judge model at temperature 0.

    When `schema` is provided, Ollama enforces structured JSON output
    and invalid JSON triggers a single retry.
    """
    if schema is not None:
        return _chat(
            DETECTOR_MODEL,
            prompt,
            temperature=DETECTOR_TEMPERATURE,
            schema=schema,
            retry_json=True,
        )
    return _chat(DETECTOR_MODEL, prompt, temperature=DETECTOR_TEMPERATURE)


def embed_texts(texts: list[str], model: str | None = None) -> list[list[float]]:
    """Return embedding vectors for one or more input strings."""
    if not texts:
        return []

    client = _get_client()
    response = client.embed(model=model or EMBED_MODEL, input=texts)
    embeddings = getattr(response, "embeddings", None)
    if embeddings is None and isinstance(response, dict):
        embeddings = response.get("embeddings")
    if not embeddings:
        raise ValueError(f"No embeddings returned from model '{model or EMBED_MODEL}'")
    return embeddings


def call_generator(prompt: str, schema: dict | None = None) -> str:
    """
    Call the generator model at low temperature (0.2).

    Used for candidate and final response generation.
    """
    if schema is not None:
        return _chat(
            GENERATOR_MODEL,
            prompt,
            temperature=GENERATOR_TEMPERATURE,
            schema=schema,
            retry_json=True,
        )
    return _chat(GENERATOR_MODEL, prompt, temperature=GENERATOR_TEMPERATURE)
