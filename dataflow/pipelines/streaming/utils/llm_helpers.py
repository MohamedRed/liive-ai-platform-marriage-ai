"""Small, credential-free helpers for the existing Vertex prompt contract."""

from __future__ import annotations

import json
import re


def parse_llm_json_output(raw_output, logger, context="LLM"):
    """Decode JSON or a single fenced JSON response; invalid output is not empty success."""
    if not isinstance(raw_output, str):
        logger.warning("%s returned non-text JSON output", context)
        return None
    text = raw_output.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.IGNORECASE | re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        # Do not log private prompts or generated interview content.
        logger.warning("%s returned invalid JSON", context)
        return None


def construct_vertex_prompt(system_instruction, user_prompt):
    """Match the existing legacy Vertex contents request shape used by L1/L3."""
    return {
        "contents": [
            {"role": "user", "parts": [{"text": system_instruction}]},
            {"role": "model", "parts": [{"text": "Understood."}]},
            {"role": "user", "parts": [{"text": user_prompt}]},
        ]
    }
