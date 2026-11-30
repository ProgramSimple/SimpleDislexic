"""System-wide typing support via pynput (Windows, X11, macOS).

The listener thread only forwards events; all state changes happen on the Qt
main thread through the ``on_change`` callback (wired with a queued signal).
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable

from simpledislexic.textinput.tracker import TypingTracker

log = logging.getLogger(__name__)


class SystemWideTyper:
    def __init__(self, on_event: Callable[[str, str], None],
                 is_own_window: Callable[[int, int], bool] = lambda x, y: False):
        """*on_event(kind, payload)*: kind is 'char', 'backspace' or 'reset'.
        Called from the hook thread - the receiver must marshal to the UI thread.
        *is_own_window(x, y)*: True for clicks on the word bar itself, which must
        not reset the word being typed in the other app."""
        self._on_event = on_event
        self._is_own_window = is_own_window
        self._kb_listener = None
        self._mouse_listener = None
        self._controller = None
        self._injecting = threading.Event()
        self.tracker = TypingTracker()

    @property
    def active(self) -> bool:
        return self._kb_listener is not None

    def start(self) -> None:
        if self.active:
            return
        from pynput import keyboard, mouse

        Key = keyboard.Key
        resets = {Key.enter, Key.tab, Key.esc, Key.up, Key.down, Key.left, Key.right,
                  Key.home, Key.end, Key.page_up, Key.page_down, Key.delete}

        def on_press(key):
            if self._injecting.is_set():
                return
            if key == Key.backspace:
                self._on_event("backspace", "")
            elif key == Key.space:
                self._on_event("char", " ")
            elif key in resets:
                self._on_event("reset", "")
            else:
                ch = getattr(key, "char", None)
                if ch and ch.isprintable():
                    self._on_event("char", ch)

        def on_click(x, y, _button, pressed):
            if pressed and not self._injecting.is_set() and not self._is_own_window(int(x), int(y)):
                self._on_event("reset", "")

        self._controller = keyboard.Controller()
        self._kb_listener = keyboard.Listener(on_press=on_press)
        self._mouse_listener = mouse.Listener(on_click=on_click)
        self._kb_listener.start()
        self._mouse_listener.start()

    def stop(self) -> None:
        for listener in (self._kb_listener, self._mouse_listener):
            if listener is not None:
                listener.stop()
        self._kb_listener = self._mouse_listener = None
        self.tracker.reset()

    def insert(self, fragment: str, word: str) -> None:
        """Replace the half-typed *fragment* in the focused app with *word* + space."""
        if self._controller is None:
            return
        from pynput import keyboard

        backspaces = self.tracker.replace_fragment(fragment, word)
        self._injecting.set()
        try:
            for _ in range(backspaces):
                self._controller.tap(keyboard.Key.backspace)
            self._controller.type(word + " ")
            time.sleep(0.05)  # let the OS deliver our own events before we listen again
        finally:
            self._injecting.clear()
