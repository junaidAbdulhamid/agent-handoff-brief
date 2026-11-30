"""Optional LLM summarizer.

The published eval uses the deterministic folder. This module is the hook for
a model that must emit the same JSON schema. It runs only when the caller
passes a client. The eval refuses to invent a score when no API key is set.
"""

from __future__ import annotations

import json
import os
from typing import Callable

from handoff_brief.schema import SCHEMA, HandoffBrief

KEY_NAMES = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GROQ_API_KEY",
    "XAI_API_KEY",
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
)

PromptClient = Callable[[str], str]


def keys_present() -> list[str]:
    return [name for name in KEY_NAMES if os.environ.get(name)]


def llm_status() -> dict[str, object]:
    present = keys_present()
    if not present:
        return {
            "used": False,
            "reason": "No API key in the environment. Checked " + ", ".join(KEY_NAMES) + ".",
            "keys_present": [],
        }
    return {
        "used": False,
        "reason": (
            "An API key is present, but this run did not call a model. "
            "Pass a client to compress_with_llm to score that path."
        ),
        "keys_present": present,
    }


def brief_prompt(log_text: str) -> str:
    return (
        "Fold the task log into a handoff brief JSON object. "
        f"The schema field must be {SCHEMA}. "
        "Keep the latest decision for each key, drop closed questions, "
        "drop invalidated steps, and list pending steps from the plan. "
        "Return JSON only.\n\n"
        f"{log_text}"
    )


def compress_with_llm(log_text: str, client: PromptClient) -> HandoffBrief:
    raw = client(brief_prompt(log_text)).strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw
        raw = raw.rsplit("```", 1)[0]
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("LLM brief was not a JSON object")
    return HandoffBrief.from_dict(data)
