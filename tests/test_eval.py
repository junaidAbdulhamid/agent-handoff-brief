from pathlib import Path

from handoff_brief.eval.harness import evaluate_all, totals
from handoff_brief.eval.protocol import TAIL_TOKEN_BUDGET, TOOL_BLOB_MIN_TOKENS
from handoff_brief.eval.runtime import run_prefix
from handoff_brief.eval.tasks import INVOICE_TOTAL_CENTS, all_tasks
from handoff_brief.log import parse_log_text
from handoff_brief.recover import recover_text
from handoff_brief.tokens import count_tokens, tail_truncate


ROOT = Path(__file__).resolve().parents[1]


def test_invoice_total_is_the_hand_calculation():
    acme = 10000 + 2500
    north_usd = 5000 * 11 // 10
    north_tax = north_usd * 800 // 10000
    north_net = north_usd + north_tax - 200
    assert acme + north_net == INVOICE_TOTAL_CENTS == 18240


def test_handoff_is_mid_task_and_tail_hides_events():
    for task in all_tasks():
        prefix = run_prefix(task)
        done, _detail = task.verify(prefix.world)
        assert done is False
        assert prefix.valid_done
        visible = tail_truncate(prefix.transcript, TAIL_TOKEN_BUDGET)
        assert parse_log_text(visible) == []
        assert count_tokens(visible) <= TAIL_TOKEN_BUDGET
        blob_tokens = count_tokens(prefix.transcript)
        assert blob_tokens > TOOL_BLOB_MIN_TOKENS


def test_conditions_follow_the_recovered_text():
    report = evaluate_all()
    grouped = totals(report["rows"])
    tasks = {task.task_id: task for task in all_tasks()}
    for task in tasks.values():
        prefix = run_prefix(task)
        by_condition = {
            row["condition"]: row
            for row in report["rows"]
            if row["task_id"] == task.task_id
        }
        valid = len(prefix.valid_done)
        for condition in ("brief", "structured_log", "full_log"):
            row = by_condition[condition]
            assert row["success"] is True, row
            assert row["wasted_redo_steps"] == 0, row
            assert row["detail"] == "ok"
        cold = by_condition["cold"]
        tail = by_condition["full_log_tail"]
        assert cold["success"] is True
        assert cold["wasted_redo_steps"] == valid
        assert tail["success"] is True
        assert tail["wasted_redo_steps"] == valid
        assert tail["context_tokens"] <= TAIL_TOKEN_BUDGET
        assert by_condition["brief"]["brief_tokens"] <= TAIL_TOKEN_BUDGET
        assert by_condition["brief"]["brief_tokens"] < by_condition["brief"]["transcript_tokens"]
        assert by_condition["brief"]["context_tokens"] == by_condition["brief"]["brief_tokens"]

    assert grouped["brief"]["succeeded"] == 6
    assert grouped["brief"]["wasted_redo_steps"] == 0
    assert grouped["cold"]["wasted_redo_steps"] > grouped["brief"]["wasted_redo_steps"]
    assert grouped["full_log"]["context_tokens"] > grouped["brief"]["context_tokens"]


def test_stale_decision_fails_the_verifier():
    task = next(task for task in all_tasks() if task.task_id == "column_migration")
    prefix = run_prefix(task)
    # Keep only the provisional column. The successor skips the revision.
    stale = recover_text(prefix.jsonl)
    assert stale.world["decisions"]["id_column"]["value"] == "customer_id"
    stale.world["decisions"]["id_column"]["value"] = "user_id"
    done = set(stale.done_ids)
    from handoff_brief.eval.runtime import continue_task

    outcome = continue_task(task, stale.world, done, set(prefix.valid_done))
    assert outcome["success"] is False


def test_published_metrics_match_a_fresh_run():
    path = ROOT / "results" / "metrics.json"
    assert path.exists(), "run python -m handoff_brief eval before the snapshot check"
    import json

    published = json.loads(path.read_text(encoding="utf-8"))
    fresh = evaluate_all()
    fresh_metrics = {
        "protocol": fresh["protocol"],
        "rows": fresh["rows"],
        "totals": totals(fresh["rows"]),
    }
    assert published == fresh_metrics
