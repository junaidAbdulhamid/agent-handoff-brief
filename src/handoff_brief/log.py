"""Task log events.

Each event records which agent made the change. That matches the task-log
shape described for Roma: every change lands with the agent that made it.
Tool noise that is not a JSON event is ignored, so a verbose transcript and
a strict JSONL log compress the same way.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

EVENT_PREFIX = "HANDOFF_EVENT "

EVENT_TYPES = {
    "task_started",
    "step_started",
    "step_completed",
    "step_invalidated",
    "artifact_written",
    "decision_made",
    "decision_revised",
    "constraint_added",
    "question_opened",
    "question_closed",
    "note",
}


@dataclass(frozen=True)
class Event:
    seq: int
    agent_id: str
    type: str
    step_id: str | None = None
    payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "seq": self.seq,
            "agent_id": self.agent_id,
            "type": self.type,
            "payload": self.payload or {},
        }
        if self.step_id is not None:
            data["step_id"] = self.step_id
        return data

    def to_line(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))


def event_from_obj(obj: Any, lineno: int) -> Event:
    if not isinstance(obj, dict):
        raise ValueError(f"line {lineno}: event must be a JSON object")
    missing = [key for key in ("seq", "agent_id", "type") if key not in obj]
    if missing:
        raise ValueError(f"line {lineno}: event missing {', '.join(missing)}")
    event_type = obj["type"]
    if event_type not in EVENT_TYPES:
        raise ValueError(f"line {lineno}: unknown event type {event_type!r}")
    payload = obj.get("payload", {})
    if not isinstance(payload, dict):
        raise ValueError(f"line {lineno}: payload must be an object")
    step_id = obj.get("step_id")
    if step_id is not None and not isinstance(step_id, str):
        raise ValueError(f"line {lineno}: step_id must be a string")
    return Event(
        seq=int(obj["seq"]),
        agent_id=str(obj["agent_id"]),
        type=str(event_type),
        step_id=step_id,
        payload=payload,
    )


def parse_log_text(text: str) -> list[Event]:
    """Parse JSONL events. Lines that are not JSON events are tool noise."""
    events: list[Event] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        raw = line.strip()
        if not raw:
            continue
        if raw.startswith(EVENT_PREFIX):
            raw = raw[len(EVENT_PREFIX) :].strip()
        if not raw.startswith("{"):
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {lineno}: invalid JSON event") from exc
        events.append(event_from_obj(obj, lineno))
    events.sort(key=lambda item: item.seq)
    return events


def dumps_jsonl(events: list[Event]) -> str:
    return "".join(event.to_line() + "\n" for event in events)
