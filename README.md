# Handoff brief
Feature Addition for Roma

A task log records every change and which agent made it. This library folds that log into a short state brief so a different agent can continue the task from the middle.

The brief has six parts: done work, pending work, constraints, artifacts, decisions, and open questions. A later decision with the same key replaces the earlier one. A closed question is dropped. An invalidated step leaves the done list. The latest write wins for each artifact.

Roma ([roma.so](https://roma.so)) routes tasks across agents and keeps a task log of those changes. There is no public Roma API this package calls. The MCP tools are the plug: a router that already has the log can call `compress_task_log` and give the brief to the next agent.

The question that prompted this is public: [can Roma switch agents halfway through a task?](https://x.com/acecreamu/status/2125973958218350943) Jan described the log landing each change with the agent that made it: [that post](https://x.com/jans/status/2126467286534160510).

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
python -m handoff_brief eval
python -m handoff_brief demo
```

`eval` rewrites `results/RESULTS.md`, `results/metrics.json`, `examples/`, and `X_POST.md` from a fresh run. `pytest` checks that `results/metrics.json` still matches that run.

Fold one log:

```bash
python -m handoff_brief compress examples/invoice_close.jsonl
python -m handoff_brief compress examples/invoice_close.jsonl --markdown
```

MCP server, stdio:

```bash
python -m handoff_brief serve
```

```json
{
  "mcpServers": {
    "handoff-brief": {
      "command": "python",
      "args": ["-m", "handoff_brief", "serve"]
    }
  }
}
```

Tools: `compress_task_log`, `render_task_brief`, `brief_token_stats`.

## What the eval actually ran

The agents are scripted playbooks, named `scripted-alpha` and `scripted-beta`. They are not Claude, ChatGPT, or Grok. Both run the same Python step functions. Alpha stops at a fixed handoff point and writes the log. Beta continues from whatever text that condition gives it. Beta has no hidden copy of Alpha's memory.

Six tasks, each checked by a verifier on the final artifact:

| Task | What "done" means |
| --- | --- |
| `invoice_close` | November invoices close at 18240 USD cents after the ACME exemption |
| `study_rooms` | Evening systems group is in the lab, because the library closes at 18:00 |
| `column_migration` | Rows are keyed `customer_id`, which replaced the earlier `user_id` guess |
| `incident_1042` | Cause is `cache_stampede`, with the cache remediations |
| `license_gate` | `gpl-tool` is gone and the required packages remain |
| `flag_rollout` | Checkout ramp is 25 percent and `tax_v2` stays off |

A step Beta executes counts as wasted redo when Alpha had already finished it correctly. Steps that were still pending do not count.

Token counts use tiktoken `cl100k_base`. The same encoding is used for every condition. These are not Claude or Grok tokens.

No model API was called. The process had none of `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `XAI_API_KEY`, `GEMINI_API_KEY`, or `OPENROUTER_API_KEY`. `handoff_brief.llm` is there for a later run that has a key. This run's numbers are from the deterministic folder only.

Each finished step appends simulated tool diagnostics (at least 1200 cl100k tokens) that are labeled `simulated_tool_output_not_state`. They are not task state. The tail condition keeps the last 1024 tokens of that transcript. That budget was fixed in `src/handoff_brief/eval/protocol.py` before this run.

## Results

From `results/metrics.json` produced by `python -m handoff_brief eval` in this environment. `pytest` replays the harness and requires the file to match.

| Condition | Success | Wasted redo steps | Steps executed | Context tokens |
| --- | ---: | ---: | ---: | ---: |
| Handoff brief | 6/6 | 0 | 19 | 3262 |
| Structured event log | 6/6 | 0 | 19 | 3535 |
| Full transcript | 6/6 | 0 | 19 | 26951 |
| Transcript tail (1024 tokens) | 6/6 | 19 | 38 | 6144 |
| Cold restart | 6/6 | 19 | 38 | 502 |

Brief handoff and the full transcript both finished 6/6 with 0 redone steps. Cold restart also finished 6/6, and redid all 19 steps that were already valid at the handoff. The 1024-token tail matched cold restart: that slice was simulated tool output, so the folder saw no events.

The full transcript is large because of those diagnostics. The structured JSONL, without the diagnostics, is 3535 tokens across the six logs. The rendered briefs are 3262. On `license_gate` the brief is larger than its JSONL (491 vs 425) because the prose repeats the state.

| Task | Transcript tokens | Structured log tokens | Brief tokens |
| --- | ---: | ---: | ---: |
| invoice_close | 5762 | 826 | 720 |
| study_rooms | 4249 | 558 | 511 |
| column_migration | 4166 | 475 | 466 |
| incident_1042 | 4266 | 563 | 497 |
| license_gate | 2881 | 425 | 491 |
| flag_rollout | 5627 | 688 | 577 |

Per-task rows are in [results/RESULTS.md](results/RESULTS.md).

## Example: invoice close

Alpha loaded the extract, dropped the duplicate invoice, recorded 8 percent tax, then recorded that ACME is exempt. Currency conversion, pricing, and the closing report were still pending. The verifier expects 18240 cents. That number is the hand calculation in `tests/test_eval.py`: ACME 12500 exempt, NORTH 5500 USD plus 440 tax minus a 200 credit.

The brief says:

- Done: ingest, dedupe, provisional tax, ACME exemption
- Pending: `fx`, `price`, `close`
- Constraint: ACME is tax exempt
- Decision: `tax_exempt_accounts = ACME` (the fold keeps this later value; the provisional list was empty)
- Open question: whether the EURUSD 1.10 rate is locked for November
- Next action: `fx`

Full files:

- [examples/invoice_close.brief.md](examples/invoice_close.brief.md) (720 cl100k tokens)
- [examples/invoice_close.jsonl](examples/invoice_close.jsonl) (826 tokens, events only)
- [examples/invoice_close.transcript.txt](examples/invoice_close.transcript.txt) (5762 tokens, events plus simulated tool output)
- [examples/invoice_close.md](examples/invoice_close.md)

The transcript starts with one event line per change, then a block of tool lines that carry no state:

```text
HANDOFF_EVENT {"agent_id":"scripted-alpha","type":"task_started", ...}
HANDOFF_EVENT {"type":"step_completed","step_id":"ingest", ...}
[tool] task=invoice_close step=ingest ... note=simulated_tool_output_not_state
```

## Log shape

JSONL, one object per line. Lines that are not JSON objects are ignored, so a verbose transcript and the JSONL fold the same events.

```json
{"agent_id":"scripted-alpha","payload":{"summary":"ACME is tax exempt"},"seq":12,"step_id":"exemption","type":"step_completed"}
```

Event types: `task_started`, `step_started`, `step_completed`, `step_invalidated`, `artifact_written`, `decision_made`, `decision_revised`, `constraint_added`, `question_opened`, `question_closed`, `note`. `agent_id` is required on every event.

The rendered brief ends with a `handoff-brief` JSON fence. Recovery uses that fence when it is intact, otherwise it folds whatever `HANDOFF_EVENT` lines are in the text it was given.
