import json

from handoff_brief.compress import compress_events
from handoff_brief.log import Event, parse_log_text
from handoff_brief.render import render_brief
from handoff_brief.recover import recover_text


def ev(seq, event_type, step_id=None, agent="scripted-alpha", fields=None, **payload):
    data = dict(fields or {})
    data.update(payload)
    return Event(seq, agent, event_type, step_id, data)


def test_last_decision_wins_and_closed_question_drops():
    events = [
        ev(
            1,
            "task_started",
            objective="ship it",
            plan=[{"id": "one", "title": "First"}, {"id": "two", "title": "Second"}],
        ),
        ev(2, "decision_made", "one", key="cause", value="database_failover", rationale="guess"),
        ev(3, "question_opened", "one", text="Is the primary unhealthy?"),
        ev(4, "step_completed", "one", summary="guessed"),
        ev(
            5,
            "decision_revised",
            "two",
            key="cause",
            value="cache_stampede",
            rationale="primary is healthy",
            supersedes="database_failover",
        ),
        ev(6, "question_closed", "two", text="Is the primary unhealthy?"),
        ev(7, "step_completed", "two", summary="revised"),
    ]
    brief = compress_events(events)
    assert [(item.key, item.value, item.supersedes) for item in brief.decisions] == [
        ("cause", "cache_stampede", "database_failover")
    ]
    assert brief.open_questions == []
    assert [item.id for item in brief.done] == ["one", "two"]
    assert brief.pending == []
    assert brief.handoff_from == "scripted-alpha"


def test_invalidation_removes_done_step():
    events = [
        ev(
            1,
            "task_started",
            objective="bundle",
            plan=[
                {"id": "collect", "title": "Collect"},
                {"id": "scan", "title": "Scan"},
                {"id": "filter", "title": "Filter"},
            ],
        ),
        ev(2, "step_started", "collect", title="Collect"),
        ev(3, "artifact_written", "collect", key="files", value=["app.py", "debug.log"], summary="all files"),
        ev(4, "step_completed", "collect", summary="collected"),
        ev(5, "constraint_added", "scan", text="Drop files that contain secrets"),
        ev(6, "step_invalidated", "scan", fields={"step_id": "collect"}),
        ev(7, "step_completed", "scan", summary="found a secret"),
    ]
    brief = compress_events(events)
    assert [item.id for item in brief.done] == ["scan"]
    assert [item.id for item in brief.pending] == ["collect", "filter"]
    assert brief.constraints == ["Drop files that contain secrets"]
    assert brief.artifacts[0].value == ["app.py", "debug.log"]
    assert brief.next_action == "collect: Collect"


def test_tool_noise_is_ignored_and_roundtrips():
    event = ev(1, "note", text="hello").to_line()
    text = f"HANDOFF_EVENT {event}\n[tool] simulated_tool_output_not_state\n"
    parsed = parse_log_text(text)
    assert len(parsed) == 1
    brief = compress_events(parsed, source_log_tokens=10)
    rendered = render_brief(brief)
    recovered = recover_text(rendered)
    assert recovered.source == "brief"
    assert recovered.brief is not None
    assert recovered.brief.log_event_count == 1
    assert json.loads(rendered.split("```handoff-brief", 1)[1].split("```", 1)[0])["schema"] == "handoff-brief/1"


def test_bad_json_event_names_the_line():
    try:
        parse_log_text("{not json}\n")
    except ValueError as exc:
        assert "line 1" in str(exc)
    else:
        raise AssertionError("expected ValueError")
