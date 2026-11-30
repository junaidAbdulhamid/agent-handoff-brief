"""MCP server a task router can call at handoff time.

Roma does not publish an API this package talks to. The tools are the plug:
a router that already stores a task log can call ``compress_task_log`` and
hand the brief to the next agent.
"""

from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer

from handoff_brief.compress import compress_text
from handoff_brief.render import render_brief
from handoff_brief.tokens import count_tokens

SERVER_INSTRUCTIONS = (
    "Fold a multi-agent task log into a handoff brief. "
    "The brief lists done work, pending work, constraints, artifacts, "
    "decisions, and open questions so a different agent can continue."
)

server = MCPServer(
    "handoff-brief",
    instructions=SERVER_INSTRUCTIONS,
)


@server.tool(
    description=(
        "Fold a JSONL task log (or a transcript containing HANDOFF_EVENT lines) "
        "into a handoff brief JSON object."
    )
)
def compress_task_log(log_text: str) -> str:
    brief = compress_text(log_text)
    return json.dumps(brief.to_dict(), indent=2, sort_keys=True)


@server.tool(
    description="Fold a task log and return the prose brief with its JSON block."
)
def render_task_brief(log_text: str) -> str:
    return render_brief(compress_text(log_text))


@server.tool(
    description="Return cl100k token counts for the log and the brief folded from it."
)
def brief_token_stats(log_text: str) -> str:
    brief = compress_text(log_text)
    rendered = render_brief(brief)
    payload = {
        "tokenizer": "tiktoken.cl100k_base",
        "log_tokens": count_tokens(log_text),
        "brief_tokens": count_tokens(rendered),
        "log_events": brief.log_event_count,
        "done": len(brief.done),
        "pending": len(brief.pending),
    }
    return json.dumps(payload, indent=2, sort_keys=True)


def main() -> None:
    server.run(transport="stdio")
