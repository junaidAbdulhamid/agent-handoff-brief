"""Fold a task log into the state a successor actually needs.

The fold is deterministic:

- a later decision with the same key replaces the earlier one
- a ``step_invalidated`` event removes that step from done
- a closed question is dropped
- the latest write wins for each artifact key
- pending work is the task plan minus steps that are still done

Tool transcripts are not state. Only JSON events are folded.
"""

from __future__ import annotations

from handoff_brief.log import Event, parse_log_text
from handoff_brief.schema import (
    Artifact,
    Decision,
    DoneItem,
    HandoffBrief,
    PendingItem,
)
from handoff_brief.tokens import count_tokens


def compress_text(text: str, *, source_log_tokens: int | None = None) -> HandoffBrief:
    tokens = count_tokens(text) if source_log_tokens is None else source_log_tokens
    return compress_events(parse_log_text(text), source_log_tokens=tokens)


def compress_events(
    events: list[Event], *, source_log_tokens: int | None = None
) -> HandoffBrief:
    objective = ""
    plan: list[dict[str, str]] = []
    titles: dict[str, str] = {}
    done: dict[str, DoneItem] = {}
    done_order: list[str] = []
    artifacts: dict[str, Artifact] = {}
    decisions: dict[str, Decision] = {}
    constraints: list[str] = []
    questions: list[str] = []
    handoff_from = ""

    for ev in events:
        handoff_from = ev.agent_id or handoff_from
        payload = ev.payload or {}
        if ev.type == "task_started":
            objective = str(payload.get("objective", objective))
            raw_plan = payload.get("plan", [])
            if isinstance(raw_plan, list):
                plan = []
                for item in raw_plan:
                    if isinstance(item, dict) and "id" in item:
                        plan.append(
                            {"id": str(item["id"]), "title": str(item.get("title", item["id"]))}
                        )
                        titles[str(item["id"])] = str(item.get("title", item["id"]))
        elif ev.type == "step_started" and ev.step_id:
            title = str(payload.get("title", titles.get(ev.step_id, ev.step_id)))
            titles[ev.step_id] = title
        elif ev.type == "step_completed" and ev.step_id:
            title = titles.get(ev.step_id, ev.step_id)
            done[ev.step_id] = DoneItem(
                id=ev.step_id,
                title=title,
                summary=str(payload.get("summary", "")),
                agent_id=ev.agent_id,
            )
            if ev.step_id not in done_order:
                done_order.append(ev.step_id)
        elif ev.type == "step_invalidated":
            step_id = str(payload.get("step_id") or ev.step_id or "")
            if step_id:
                done.pop(step_id, None)
                done_order = [item for item in done_order if item != step_id]
        elif ev.type == "artifact_written":
            key = str(payload.get("key", ""))
            if key:
                artifacts[key] = Artifact(
                    key=key,
                    value=payload.get("value"),
                    summary=str(payload.get("summary", "")),
                    agent_id=ev.agent_id,
                )
        elif ev.type in ("decision_made", "decision_revised"):
            key = str(payload.get("key", ""))
            if not key:
                continue
            previous = decisions.get(key)
            supersedes = payload.get("supersedes")
            if not supersedes and previous is not None and previous.value:
                supersedes = previous.value
            decisions[key] = Decision(
                key=key,
                value=str(payload.get("value", "")),
                rationale=str(payload.get("rationale", "")),
                agent_id=ev.agent_id,
                supersedes=str(supersedes) if supersedes else None,
            )
        elif ev.type == "constraint_added":
            text = str(payload.get("text", "")).strip()
            if text and text not in constraints:
                constraints.append(text)
        elif ev.type == "question_opened":
            text = str(payload.get("text", "")).strip()
            if text and text not in questions:
                questions.append(text)
        elif ev.type == "question_closed":
            text = str(payload.get("text", "")).strip()
            questions = [item for item in questions if item != text]

    done_items = [done[step_id] for step_id in done_order if step_id in done]
    done_ids = {item.id for item in done_items}
    if plan:
        pending = [
            PendingItem(id=item["id"], title=item["title"])
            for item in plan
            if item["id"] not in done_ids
        ]
    else:
        pending = []

    next_action = ""
    if pending:
        next_action = f"{pending[0].id}: {pending[0].title}"

    return HandoffBrief(
        objective=objective,
        handoff_from=handoff_from,
        done=done_items,
        pending=pending,
        constraints=constraints,
        artifacts=list(artifacts.values()),
        decisions=list(decisions.values()),
        open_questions=questions,
        next_action=next_action,
        log_event_count=len(events),
        source_log_tokens=source_log_tokens,
    )
