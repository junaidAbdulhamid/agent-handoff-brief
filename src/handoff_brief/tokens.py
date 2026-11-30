"""Token counts for comparing a brief with the log it came from.

Counts use tiktoken's ``cl100k_base`` encoding (the GPT-4 byte-pair
vocabulary). The same encoding is used for every condition, so the
comparison is exact for this tokenizer. These are not Claude or Grok tokens.
"""

from __future__ import annotations

from functools import lru_cache

import tiktoken

TOKENIZER_NAME = "tiktoken.cl100k_base"


@lru_cache(maxsize=1)
def encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    if not text:
        return 0
    return len(encoding().encode(text))


def tail_truncate(text: str, budget: int) -> str:
    """Keep the last ``budget`` tokens.

    A next agent that can only reread the end of a long log sees this slice.
    The cut is on token boundaries, then decoded back to text.
    """
    if budget <= 0 or not text:
        return ""
    ids = encoding().encode(text)
    if len(ids) <= budget:
        return text
    return encoding().decode(ids[-budget:])
