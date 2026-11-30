"""Render a brief as prose plus a machine-readable JSON block.

The prose is what a person (or a later model) reads. The fenced JSON is the
state the successor restores. Recovery prefers the JSON block.
"""

from __future__ import annotations

import json
from typing import Any

from handoff_brief.schema import HandoffBrief

FENCE_OPEN = "```handoff-brief"
FENCE_CLOSE = "```"


def _preview(value: Any) -> str:
    if isinstance(value, list):
        return f"{len(value)} items"
    if isinstance(value, dict):
        keys = ", ".join(list(value.keys())[:6])
        return f"object ({keys})" if keys else "object"
    text = str(value)
    if len(text) > 80:
        return text[:77] + "..."
    return text


def render_brief(brief: HandoffBrief) -> str:
    lines: list[str] = [
        "# Handoff brief",
        "",
        f"Objective: {brief.objective}",
        f"Handoff from: {brief.handoff_from or 'unknown'}",
        f"Events folded: {brief.log_event_count}",
    ]
    if brief.source_log_tokens is not None:
        lines.append(f"Source log tokens (cl100k): {brief.source_log_tokens}")
    lines.append("")
    lines.append("## Done")
    if brief.done:
        for item in brief.done:
            who = f" ({item.agent_id})" if item.agent_id else ""
            lines.append(f"- {item.id}: {item.summary}{who}")
    else:
        lines.append("- Nothing completed yet.")
    lines.append("")
    lines.append("## Pending")
    if brief.pending:
        for item in brief.pending:
            lines.append(f"- {item.id}: {item.title}")
    else:
        lines.append("- Nothing pending.")
    lines.append("")
    lines.append("## Constraints")
    if brief.constraints:
        for item in brief.constraints:
            lines.append(f"- {item}")
    else:
        lines.append("- None recorded.")
    lines.append("")
    lines.append("## Artifacts")
    if brief.artifacts:
        for item in brief.artifacts:
            lines.append(f"- {item.key}: {item.summary or _preview(item.value)}")
    else:
        lines.append("- None recorded.")
    lines.append("")
    lines.append("## Decisions")
    if brief.decisions:
        for item in brief.decisions:
            extra = f" Replaces: {item.supersedes}." if item.supersedes else ""
            why = f" {item.rationale}" if item.rationale else ""
            who = f" ({item.agent_id})" if item.agent_id else ""
            lines.append(f"- {item.key} = {item.value}{who}.{why}{extra}")
    else:
        lines.append("- None recorded.")
    lines.append("")
    lines.append("## Open questions")
    if brief.open_questions:
        for item in brief.open_questions:
            lines.append(f"- {item}")
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Next action")
    lines.append(brief.next_action or "Stop. The plan is complete.")
    lines.append("")
    payload = json.dumps(brief.to_dict(), sort_keys=True, separators=(",", ":"))
    lines.append(FENCE_OPEN)
    lines.append(payload)
    lines.append(FENCE_CLOSE)
    lines.append("")
    return "\n".join(lines)
