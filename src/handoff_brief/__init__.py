"""Fold a task log into a handoff brief another agent can continue from."""

from handoff_brief.compress import compress_events, compress_text
from handoff_brief.render import render_brief
from handoff_brief.schema import SCHEMA, HandoffBrief

__all__ = [
    "SCHEMA",
    "HandoffBrief",
    "compress_events",
    "compress_text",
    "render_brief",
]

__version__ = "0.1.0"
