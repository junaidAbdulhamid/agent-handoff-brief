"""Run every task under every context condition and measure the result."""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass
from typing import Any

from handoff_brief.compress import compress_events
from handoff_brief.llm import llm_status
from handoff_brief.recover import recover_text
from handoff_brief.render import render_brief
from handoff_brief.tokens import count_tokens, tail_truncate

from .protocol import CONDITIONS, TAIL_TOKEN_BUDGET, TOKENIZER
from .runtime import PrefixRun, Task, cold_spec, continue_task, run_prefix
from .tasks import all_tasks


@dataclass
class Row:
    task_id: str
    condition: str
    success: bool
    wasted_redo_steps: int
    steps_executed: int
    context_tokens: int
    transcript_tokens: int
    structured_log_tokens: int
    brief_tokens: int
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _context_text(condition: str, packet: str) -> str:
    if condition == "full_log_tail":
        return tail_truncate(packet, TAIL_TOKEN_BUDGET)
    if condition == "brief" and count_tokens(packet) > TAIL_TOKEN_BUDGET:
        return tail_truncate(packet, TAIL_TOKEN_BUDGET)
    return packet


def evaluate_task(task: Task) -> tuple[list[Row], dict[str, Any]]:
    prefix: PrefixRun = run_prefix(task)
    unfinished, why = task.verify(prefix.world)
    if unfinished:
        raise RuntimeError(f"{task.task_id} was already complete at the handoff point ({why})")
    transcript_tokens = count_tokens(prefix.transcript)
    structured_tokens = count_tokens(prefix.jsonl)
    brief = compress_events(prefix.events, source_log_tokens=transcript_tokens)
    brief_text = render_brief(brief)
    brief_tokens = count_tokens(brief_text)
    packets = {
        "brief": brief_text,
        "structured_log": prefix.jsonl,
        "full_log": prefix.transcript,
        "full_log_tail": prefix.transcript,
        "cold": cold_spec(task),
    }
    rows: list[Row] = []
    for condition in CONDITIONS:
        text = _context_text(condition, packets[condition])
        recovered = recover_text(text)
        outcome = continue_task(
            task,
            copy.deepcopy(recovered.world),
            set(recovered.done_ids),
            set(prefix.valid_done),
        )
        rows.append(
            Row(
                task_id=task.task_id,
                condition=condition,
                success=bool(outcome["success"]),
                wasted_redo_steps=int(outcome["wasted_redo_steps"]),
                steps_executed=int(outcome["steps_executed"]),
                context_tokens=count_tokens(text),
                transcript_tokens=transcript_tokens,
                structured_log_tokens=structured_tokens,
                brief_tokens=brief_tokens,
                detail=str(outcome["detail"]),
            )
        )
    example = {
        "task_id": task.task_id,
        "objective": task.objective,
        "handoff_after": [step.id for step in task.steps[: task.handoff_after]],
        "pending": [step.id for step in task.steps[task.handoff_after :]],
        "valid_done": sorted(prefix.valid_done),
        "jsonl": prefix.jsonl,
        "transcript": prefix.transcript,
        "brief_markdown": brief_text,
        "brief": brief.to_dict(),
    }
    return rows, example


def evaluate_all() -> dict[str, Any]:
    rows: list[Row] = []
    examples: dict[str, Any] = {}
    for task in all_tasks():
        task_rows, example = evaluate_task(task)
        rows.extend(task_rows)
        examples[task.task_id] = example
    return {
        "protocol": {
            "agents": "scripted-alpha performs the prefix; scripted-beta continues",
            "agents_are_language_models": False,
            "tokenizer": TOKENIZER,
            "tail_token_budget": TAIL_TOKEN_BUDGET,
            "conditions": list(CONDITIONS),
            "wasted_redo_definition": (
                "A step the successor executes that was already valid at the handoff. "
                "Steps that were still pending do not count as redo."
            ),
            "llm": llm_status(),
        },
        "rows": [row.to_dict() for row in rows],
        "examples": examples,
    }


def totals(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    grouped: dict[str, dict[str, int]] = {}
    for condition in CONDITIONS:
        selected = [row for row in rows if row["condition"] == condition]
        grouped[condition] = {
            "tasks": len(selected),
            "succeeded": sum(1 for row in selected if row["success"]),
            "wasted_redo_steps": sum(row["wasted_redo_steps"] for row in selected),
            "steps_executed": sum(row["steps_executed"] for row in selected),
            "context_tokens": sum(row["context_tokens"] for row in selected),
            "transcript_tokens": sum(row["transcript_tokens"] for row in selected),
            "structured_log_tokens": sum(row["structured_log_tokens"] for row in selected),
            "brief_tokens": sum(row["brief_tokens"] for row in selected),
        }
    return grouped
