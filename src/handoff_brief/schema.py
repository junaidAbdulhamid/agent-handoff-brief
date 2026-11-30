"""Handoff brief schema.

A brief is the folded state of a task log: what is already done, what is
still pending, the constraints and decisions that still apply, the artifacts
the next agent needs, and questions nobody has closed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SCHEMA = "handoff-brief/1"


@dataclass
class DoneItem:
    id: str
    title: str
    summary: str
    agent_id: str

    def to_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "title": self.title,
            "summary": self.summary,
            "agent_id": self.agent_id,
        }


@dataclass
class PendingItem:
    id: str
    title: str

    def to_dict(self) -> dict[str, str]:
        return {"id": self.id, "title": self.title}


@dataclass
class Artifact:
    key: str
    value: Any
    summary: str
    agent_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "value": self.value,
            "summary": self.summary,
            "agent_id": self.agent_id,
        }


@dataclass
class Decision:
    key: str
    value: str
    rationale: str
    agent_id: str
    supersedes: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "key": self.key,
            "value": self.value,
            "rationale": self.rationale,
            "agent_id": self.agent_id,
        }
        if self.supersedes is not None:
            data["supersedes"] = self.supersedes
        return data


@dataclass
class HandoffBrief:
    objective: str
    handoff_from: str
    done: list[DoneItem] = field(default_factory=list)
    pending: list[PendingItem] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    artifacts: list[Artifact] = field(default_factory=list)
    decisions: list[Decision] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    next_action: str = ""
    log_event_count: int = 0
    source_log_tokens: int | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "schema": SCHEMA,
            "objective": self.objective,
            "handoff_from": self.handoff_from,
            "done": [item.to_dict() for item in self.done],
            "pending": [item.to_dict() for item in self.pending],
            "constraints": list(self.constraints),
            "artifacts": [item.to_dict() for item in self.artifacts],
            "decisions": [item.to_dict() for item in self.decisions],
            "open_questions": list(self.open_questions),
            "next_action": self.next_action,
            "log_event_count": self.log_event_count,
        }
        if self.source_log_tokens is not None:
            data["source_log_tokens"] = self.source_log_tokens
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HandoffBrief:
        if data.get("schema") not in (None, SCHEMA):
            raise ValueError(f"unsupported brief schema: {data.get('schema')}")
        return cls(
            objective=str(data.get("objective", "")),
            handoff_from=str(data.get("handoff_from", "")),
            done=[
                DoneItem(
                    id=item["id"],
                    title=item.get("title", item["id"]),
                    summary=item.get("summary", ""),
                    agent_id=item.get("agent_id", ""),
                )
                for item in data.get("done", [])
            ],
            pending=[
                PendingItem(id=item["id"], title=item.get("title", item["id"]))
                for item in data.get("pending", [])
            ],
            constraints=[str(item) for item in data.get("constraints", [])],
            artifacts=[
                Artifact(
                    key=item["key"],
                    value=item.get("value"),
                    summary=item.get("summary", ""),
                    agent_id=item.get("agent_id", ""),
                )
                for item in data.get("artifacts", [])
            ],
            decisions=[
                Decision(
                    key=item["key"],
                    value=str(item.get("value", "")),
                    rationale=item.get("rationale", ""),
                    agent_id=item.get("agent_id", ""),
                    supersedes=item.get("supersedes"),
                )
                for item in data.get("decisions", [])
            ],
            open_questions=[str(item) for item in data.get("open_questions", [])],
            next_action=str(data.get("next_action", "")),
            log_event_count=int(data.get("log_event_count", 0)),
            source_log_tokens=(
                int(data["source_log_tokens"]) if "source_log_tokens" in data else None
            ),
        )
