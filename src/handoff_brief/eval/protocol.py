"""Pre-registered eval protocol.

These constants were chosen before the published run. They describe the
experiment. They are not tuned after looking at a score.

Agents are scripted. They share the task playbook (the step functions). The
only thing that changes between conditions is the text the successor is
allowed to recover state from. No language model is called, and no success
bit is hardcoded.
"""

from __future__ import annotations

# A successor that only rereads the end of a verbose log gets this many tokens.
TAIL_TOKEN_BUDGET = 1024

# Each finished step appends simulated tool diagnostics at least this long,
# so a 1024-token tail falls inside the diagnostic and not on an event line.
TOOL_BLOB_MIN_TOKENS = 1200

TOKENIZER = "tiktoken.cl100k_base"
AGENT_ID = "scripted-alpha"
SUCCESSOR_LABEL = "scripted-beta"

CONDITIONS = (
    "brief",
    "structured_log",
    "full_log",
    "full_log_tail",
    "cold",
)
