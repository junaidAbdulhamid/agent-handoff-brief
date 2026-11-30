import asyncio
import json

from handoff_brief.llm import brief_prompt, compress_with_llm
from handoff_brief.log import Event, dumps_jsonl
from handoff_brief.mcp_server import server
from handoff_brief.schema import SCHEMA


def _log() -> str:
    event = Event(
        1,
        "scripted-alpha",
        "task_started",
        None,
        {"objective": "note the handoff", "plan": [{"id": "write", "title": "Write the note"}]},
    )
    done = Event(2, "scripted-alpha", "step_completed", "write", {"summary": "wrote the note"})
    return dumps_jsonl([event, done])


def test_mcp_tools_fold_a_log():
    async def run():
        tools = await server.list_tools()
        names = sorted(tool.name for tool in tools)
        assert names == ["brief_token_stats", "compress_task_log", "render_task_brief"]
        result = await server.call_tool("compress_task_log", {"log_text": _log()})
        text = result.content[0].text
        payload = json.loads(text)
        assert payload["schema"] == SCHEMA
        assert payload["done"][0]["id"] == "write"
        assert payload["pending"] == []
        stats = await server.call_tool("brief_token_stats", {"log_text": _log()})
        counted = json.loads(stats.content[0].text)
        assert counted["log_events"] == 2
        assert counted["brief_tokens"] > 0
        assert counted["tokenizer"] == "tiktoken.cl100k_base"

    asyncio.run(run())


def test_llm_client_must_return_the_schema():
    log = _log()
    assert SCHEMA in brief_prompt(log)

    def client(prompt: str) -> str:
        assert "note the handoff" in prompt
        return json.dumps(
            {
                "schema": SCHEMA,
                "objective": "note the handoff",
                "handoff_from": "scripted-alpha",
                "done": [
                    {
                        "id": "write",
                        "title": "Write the note",
                        "summary": "wrote the note",
                        "agent_id": "scripted-alpha",
                    }
                ],
                "pending": [],
                "constraints": [],
                "artifacts": [],
                "decisions": [],
                "open_questions": [],
                "next_action": "",
                "log_event_count": 2,
            }
        )

    brief = compress_with_llm(log, client)
    assert brief.done[0].summary == "wrote the note"

    def broken(_prompt: str) -> str:
        return "not-json"

    try:
        compress_with_llm(log, broken)
    except json.JSONDecodeError:
        pass
    else:
        raise AssertionError("garbage model output must not become a score")
