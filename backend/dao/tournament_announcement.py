"""A tournament's announcement lines (SB-1797, SB-1973).

An announcement is up to ``MAX_LINES`` messages, one per line, each at most
``MAX_LINE_LENGTH`` characters: one line on a phone. The page shows one of
them, picked on each page load. Mirrors the tournaments_announcement_check
constraint.
"""

from __future__ import annotations

MAX_LINES = 5
MAX_LINE_LENGTH = 160
# Every line full, plus the newlines between them: the API's outer bound.
MAX_TEXT_LENGTH = MAX_LINES * MAX_LINE_LENGTH + (MAX_LINES - 1)


def announcement_lines(text: str | None) -> list[str]:
    """The non-blank lines of ``text``, each stripped, in order."""
    if not text:
        return []
    return [line.strip() for line in text.splitlines() if line.strip()]


def normalize_announcement(text: str | None) -> str | None:
    """``text`` as stored: stripped lines joined by newlines; None when blank."""
    lines = announcement_lines(text)
    return "\n".join(lines) or None


def announcement_error(text: str | None) -> str | None:
    """Why ``text`` is not a valid announcement, or None when it is."""
    lines = announcement_lines(text)
    if len(lines) > MAX_LINES:
        return f"at most {MAX_LINES} announcement lines"
    if any(len(line) > MAX_LINE_LENGTH for line in lines):
        return f"each announcement line is at most {MAX_LINE_LENGTH} characters"
    return None
