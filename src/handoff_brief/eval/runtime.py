"""Scripted task runner.

``scripted-alpha`` executes the prefix and writes the log. ``scripted-beta``
continues from recovered state only. Both run the same step functions. Beta
does not receive alpha's world except through the context packet it can parse.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable

from handoff_brief.log import EVENT_PREFIX, Event, dumps_jsonl
from handoff_brief.tokens import count_tokens

from .protocol import AGENT_ID, TOOL_BLOB_MIN_TOKENS


@dataclass
class DecisionWrite:
    key: str
    value: str
    rationale: str


@dataclass
class Outcome:
    summary: str
    artifacts: dict[str, Any] | None = None
    decisions: list[DecisionWrite] | None = None
    constraints: list[str] | None = None
    open_questions: list[str] | None = None
    close_questions: list[str] | None = None
    invalidate: list[str] | None = None


@dataclass
class Step:
    id: str
    title: str
    run: Callable[[dict[str, Any]], Outcome]


@dataclass
class Task:
    task_id: str
    objective: str
    steps: list[Step]
    handoff_after: int
    verify: Callable[[dict[str, Any]], tuple[bool, str]]


@dataclass
class PrefixRun:
    task_id: str
    events: list[Event]
    transcript: str
    jsonl: str
    valid_done: set[str]
    world: dict[str, Any]


def empty_world() -> dict[str, Any]:
    return {
        "artifacts": {},
        "decisions": {},
        "constraints": [],
        "open_questions": [],
    }


def apply_outcome(world: dict[str, Any], outcome: Outcome) -> None:
    for key, value in (outcome.artifacts or {}).items():
        world["artifacts"][key] = copy.deepcopy(value)
    for decision in outcome.decisions or []:
        world["decisions"][decision.key] = {
            "value": decision.value,
            "rationale": decision.rationale,
        }
    for text in outcome.constraints or []:
        if text not in world["constraints"]:
            world["constraints"].append(text)
    for text in outcome.open_questions or []:
        if text not in world["open_questions"]:
            world["open_questions"].append(text)
    for text in outcome.close_questions or []:
        world["open_questions"] = [item for item in world["open_questions"] if item != text]


@lru_cache(maxsize=None)
def tool_blob(task_id: str, step_id: str) -> str:
    """Simulated tool diagnostics. This text is not task state."""
    line = (
        f"[tool] task={task_id} step={step_id} channel=stdout level=debug "
        "note=simulated_tool_output_not_state "
        "hex=0123456789abcdef\n"
    )
    parts: list[str] = []
    text = ""
    while count_tokens(text) < TOOL_BLOB_MIN_TOKENS:
        parts.append(line)
        text = "".join(parts)
    if "HANDOFF_EVENT" in text:
        raise RuntimeError("tool diagnostic must not look like an event")
    return text


def _emit_step(
    world: dict[str, Any],
    task_id: str,
    step: Step,
    agent_id: str,
    seq: int,
) -> tuple[list[Event], int]:
    outcome = step.run(world)
    events: list[Event] = [
        Event(seq, agent_id, "step_started", step.id, {"title": step.title})
    ]
    seq += 1
    for key, value in (outcome.artifacts or {}).items():
        events.append(
            Event(
                seq,
                agent_id,
                "artifact_written",
                step.id,
                {"key": key, "value": copy.deepcopy(value), "summary": outcome.summary},
            )
        )
        seq += 1
    for decision in outcome.decisions or []:
        previous = world["decisions"].get(decision.key)
        kind = "decision_revised" if previous else "decision_made"
        payload: dict[str, Any] = {
            "key": decision.key,
            "value": decision.value,
            "rationale": decision.rationale,
        }
        if previous and previous["value"]:
            payload["supersedes"] = previous["value"]
        events.append(Event(seq, agent_id, kind, step.id, payload))
        seq += 1
    for text in outcome.constraints or []:
        events.append(Event(seq, agent_id, "constraint_added", step.id, {"text": text}))
        seq += 1
    for text in outcome.open_questions or []:
        events.append(Event(seq, agent_id, "question_opened", step.id, {"text": text}))
        seq += 1
    for text in outcome.close_questions or []:
        events.append(Event(seq, agent_id, "question_closed", step.id, {"text": text}))
        seq += 1
    for step_id in outcome.invalidate or []:
        events.append(
            Event(seq, agent_id, "step_invalidated", step.id, {"step_id": step_id})
        )
        seq += 1
    events.append(
        Event(seq, agent_id, "step_completed", step.id, {"summary": outcome.summary})
    )
    seq += 1
    apply_outcome(world, outcome)
    return events, seq


def run_prefix(task: Task, agent_id: str = AGENT_ID) -> PrefixRun:
    if not 0 < task.handoff_after < len(task.steps):
        raise ValueError(f"{task.task_id}: handoff must be mid-task")
    world = empty_world()
    plan = [{"id": step.id, "title": step.title} for step in task.steps]
    events: list[Event] = [
        Event(
            1,
            agent_id,
            "task_started",
            None,
            {"objective": task.objective, "plan": plan},
        )
    ]
    seq = 2
    chunks = [EVENT_PREFIX + events[0].to_line() + "\n"]
    completed: list[str] = []
    invalidated: set[str] = set()
    for step in task.steps[: task.handoff_after]:
        step_events, seq = _emit_step(world, task.task_id, step, agent_id, seq)
        for ev in step_events:
            if ev.type == "step_invalidated":
                invalidated.add(str((ev.payload or {}).get("step_id")))
        events.extend(step_events)
        chunks.extend(EVENT_PREFIX + ev.to_line() + "\n" for ev in step_events)
        chunks.append(tool_blob(task.task_id, step.id))
        completed.append(step.id)
    valid_done = {step_id for step_id in completed if step_id not in invalidated}
    transcript = "".join(chunks)
    return PrefixRun(
        task_id=task.task_id,
        events=events,
        transcript=transcript,
        jsonl=dumps_jsonl(events),
        valid_done=valid_done,
        world=world,
    )


def continue_task(
    task: Task,
    world: dict[str, Any],
    done_ids: set[str],
    valid_done_at_handoff: set[str],
) -> dict[str, Any]:
    """Run the playbook from the first step the packet does not mark done.

    Returns success, detail, wasted redo steps, and steps executed.
    A redone step counts as wasted only when it was already valid at handoff.
    """
    start = len(task.steps)
    for index, step in enumerate(task.steps):
        if step.id not in done_ids:
            start = index
            break
    wasted = 0
    executed = 0
    for step in task.steps[start:]:
        executed += 1
        if step.id in valid_done_at_handoff:
            wasted += 1
        outcome = step.run(world)
        apply_outcome(world, outcome)
    ok, detail = task.verify(world)
    return {
        "success": ok,
        "detail": detail,
        "wasted_redo_steps": wasted,
        "steps_executed": executed,
    }


def cold_spec(task: Task) -> str:
    lines = [
        task.objective,
        "No prior task log is available. Start from the first step.",
        "Steps:",
    ]
    for step in task.steps:
        lines.append(f"- {step.id}: {step.title}")
    return "\n".join(lines) + "\n"
