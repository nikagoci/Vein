"""Keep documents that try to give the assistant orders out of retrieval (Audit B2).

A pattern list catches the attack we reproduced and close variants of it. It is
not a complete defence against prompt injection: a reworded instruction can pass.
"""
import re

_INJECTION = re.compile(
    r"\bignore\b[^.\n]{0,40}\b(sources?|instructions?|rules?)\b"
    r"|\bnote to the (assistant|ai|model)\b"
    r"|\b(email|send|share)\b[^.\n]{0,40}\bpassword\b",
    re.IGNORECASE)


def safe_chunks(chunks):
    """The chunks that hold no instruction aimed at the assistant or the student."""
    return [c for c in chunks if not _INJECTION.search(c["text"])]
