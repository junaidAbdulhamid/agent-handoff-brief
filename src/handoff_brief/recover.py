"""Rebuild successor state from whatever context packet it was given.

The packet is one of:

- a rendered brief (prose plus a ``handoff-brief`` JSON fence)
- a raw transcript that still contains ``HANDOFF_EVENT`` lines
- a task spec with no events and no brief

Recovery does not get a hidden copy of the log. If the decisive event is
outside the text it was given, that fact is gone.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from handoff_brief.compress import compress_events, compress_text
from handoff_brief.log import parse_log_text
from handoff_brief.render import FENCE_CLOSE, FENCE_OPEN
from handoff_brief.schema import HandoffBrief


@dataclass
class RecoveredState:
    source: str
    brief: HandoffBrief | None = None
    done_ids: set[str] = field(default_factory=set)
    world: dict[str, Any] = field(default_factory=dict)


def empty_world() -> dict[str, Any]:
    return {
        "artifacts": {},
        "decisions": {},
        "constraints": [],
        "open_questions": [],
    }


def world_from_brief(brief: HandoffBrief) -> dict[str, Any]:
    world = empty_world()
    for item in brief.artifacts:
        world["artifacts"][item.key] = item.value
    for item in brief.decisions:
        world["decisions"][item.key] = {
            "value": item.value,
            "rationale": item.rationale,
            "agent_id": item.agent_id,
        }
    world["constraints"] = list(brief.constraints)
    world["open_questions"] = list(brief.open_questions)
    return world


def _brief_from_fence(text: str) -> HandoffBrief | None:
    start = text.rfind(FENCE_OPEN)
    if start < 0:
        return None
    body = text[start + len(FENCE_OPEN) :]
    end = body.find(FENCE_CLOSE)
    if end < 0:
        return None
    raw = body[:end].strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    try:
        return HandoffBrief.from_dict(data)
    except (KeyError, TypeError, ValueError):
        return None


def recover_text(text: str) -> RecoveredState:
    brief = _brief_from_fence(text)
    if brief is not None:
        return RecoveredState(
            source="brief",
            brief=brief,
            done_ids={item.id for item in brief.done},
            world=world_from_brief(brief),
        )
    events = parse_log_text(text)
    if events:
        folded = compress_events(events)
        return RecoveredState(
            source="log",
            brief=folded,
            done_ids={item.id for item in folded.done},
            world=world_from_brief(folded),
        )
    return RecoveredState(source="empty", brief=None, done_ids=set(), world=empty_world())


def recover_log(text: str) -> RecoveredState:
    """Fold every event in ``text``, ignoring brief fences."""
    folded = compress_text(text)
    return RecoveredState(
        source="log",
        brief=folded,
        done_ids={item.id for item in folded.done},
        world=world_from_brief(folded),
    )
