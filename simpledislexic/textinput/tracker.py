"""Pure word-buffer logic for system-wide typing (unit-testable, no OS hooks)."""
from __future__ import annotations

MAX_CONTEXT = 120


class TypingTracker:
    """Mirrors what the user is typing in another app, as well as we can tell.

    Only the last ~120 characters are kept, in memory, never written anywhere.
    """

    def __init__(self) -> None:
        self.text = ""

    def char(self, ch: str) -> None:
        self.text = (self.text + ch)[-MAX_CONTEXT:]

    def backspace(self) -> None:
        self.text = self.text[:-1]

    def reset(self) -> None:
        """Cursor moved / clicked elsewhere: we no longer know the context."""
        self.text = ""

    def replace_fragment(self, fragment: str, word: str, trailing: str = " ") -> int:
        """Apply an accepted suggestion; returns how many backspaces to send."""
        n = len(fragment)
        if n and self.text.endswith(fragment):
            self.text = self.text[:-n]
        self.text = (self.text + word + trailing)[-MAX_CONTEXT:]
        return n
