"""Global hotkey listener backed by ``pynput``.

The listener runs in its own thread (managed by ``pynput``); the supplied
callback is invoked from that thread, so callers that touch Qt should hand in a
Qt signal's ``emit`` (delivered to the GUI thread via a queued connection).

Global hotkeys are Windows-only: ``pynput`` comes from the ``capture`` extra,
which only installs on Windows. Elsewhere, or without the extra,
:func:`global_hotkeys_supported` is False and :meth:`HotkeyListener.start` raises.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable, Sequence
from functools import partial
from typing import Any, Final

try:
    from pynput import keyboard

    PYNPUT_AVAILABLE = True
except ImportError:  # the Windows-only `capture` extra is not installed
    PYNPUT_AVAILABLE = False

logger = logging.getLogger(__name__)

#: ``sys.platform`` value of the only platform global hotkeys are shipped for.
HOTKEY_PLATFORM = "win32"


def global_hotkeys_supported(platform: str = sys.platform) -> bool:
    """Report whether global hotkeys can be captured on this machine.

    Args:
        platform (str): The ``sys.platform`` value to check. Defaults to the
            running interpreter's platform.

    Returns:
        bool: True on Windows with the ``capture`` extra installed.
    """
    return platform == HOTKEY_PLATFORM and PYNPUT_AVAILABLE


#: Names Qt gives to some keys, and the ones of the listener.
_KEY_ALIASES: Final[dict[str, str]] = {
    "meta": "cmd",
    "super": "cmd",
    "win": "cmd",
    "pgup": "page_up",
    "pgdown": "page_down",
    "ins": "insert",
    "del": "delete",
    "escape": "esc",
    "return": "enter",
    "backtab": "tab",
    "print": "print_screen",
    "scrolllock": "scroll_lock",
    "capslock": "caps_lock",
    "numlock": "num_lock",
    "media play": "media_play_pause",
    "toggle media play/pause": "media_play_pause",
    "media stop": "media_stop",
    "media previous": "media_previous",
    "media next": "media_next",
    "volume up": "media_volume_up",
    "volume down": "media_volume_down",
    "volume mute": "media_volume_mute",
}

#: Named keys the listener understands.
_NAMED_KEYS: Final[frozenset[str]] = frozenset(
    {
        *(f"f{number}" for number in range(1, 25)),
        *(name for name in _KEY_ALIASES.values()),
        *("ctrl", "shift", "alt", "alt_gr", "up", "down", "left", "right"),
        *("home", "end", "space", "backspace", "pause", "menu"),
    }
)

#: Keypad keys the listener tells apart. It never reports the character of the digits.
_KEYPAD_CHARACTERS: Final[frozenset[str]] = frozenset({"+", "-", "*"})


def _split_hotkey(key: str) -> list[str]:
    """Split a key spec into its keys.

    Args:
        key (str): The key spec, where ``"+"`` separates keys but can also be the last one.

    Returns:
        list[str]: The keys.
    """
    spec = key.strip()
    if spec == "+":
        return ["+"]
    if spec.endswith("++"):
        return [*_split_hotkey(spec[:-2]), "+"]
    return [part.strip() for part in spec.split("+") if part.strip()]


def to_global_hotkey(key: str) -> str:
    """Convert a human key spec to ``pynput`` ``GlobalHotKeys`` syntax.

    Single characters are passed through; named keys are wrapped in angle
    brackets. ``"+"`` separates combination members. For example ``"F9"`` becomes
    ``"<f9>"`` and ``"ctrl+s"`` becomes ``"<ctrl>+s"``.

    Args:
        key (str): The configured key spec (e.g. ``"F9"`` or ``"ctrl+shift+s"``).

    Returns:
        str: The hotkey string understood by ``pynput.keyboard.GlobalHotKeys``.

    Raises:
        ValueError: If ``key`` is empty or the listener would never recognise it.
    """
    names = [
        part.lower().removeprefix("<").removesuffix(">") or part for part in _split_hotkey(key)
    ]
    if not names:
        raise ValueError("Hotkey spec is empty")

    on_keypad = "num" in names
    members = [name for name in names if name != "num"]
    # Qt writes the symbol that Shift gives, and the listener reports the plain key.
    shifted_symbol = "shift" in members and any(
        len(name) == 1 and not name.isalnum() for name in members
    )
    if not members or (shifted_symbol and not on_keypad):
        raise ValueError(f"The key '{key}' cannot be used as a hotkey")

    tokens: list[str] = []
    for member in members:
        name = _KEY_ALIASES.get(member, member)
        usable = (
            (not on_keypad or name in _KEYPAD_CHARACTERS)
            if len(name) == 1
            else (name in _NAMED_KEYS)
        )
        if not usable:
            raise ValueError(f"The key '{key}' cannot be used as a hotkey")
        tokens.append(name if len(name) == 1 else f"<{name}>")
    return "+".join(tokens)


def _call_all(callbacks: list[Callable[[], None]]) -> None:
    """Call the callbacks of every method that shares a hotkey.

    Args:
        callbacks (list[Callable[[], None]]): The callbacks, in order.
    """
    for callback in callbacks:
        callback()


class HotkeyListener:
    """Start and stop one global listener that dispatches several hotkeys.

    A single ``pynput.keyboard.GlobalHotKeys`` instance registers every binding
    and routes each key press to its own callback, so the application needs just
    one OS-level keyboard hook regardless of how many methods use a hotkey.
    """

    def __init__(self, bindings: Sequence[tuple[str, Callable[[], None]]]) -> None:
        """Initialize the listener from the hotkeys and their callbacks.

        Args:
            bindings (Sequence[tuple[str, Callable[[], None]]]): Each key spec (e.g.
                ``"F9"``) and the callback invoked (from the listener thread) when
                that hotkey fires. A hotkey that appears twice invokes both.

        Raises:
            ValueError: If ``bindings`` is empty or a key spec cannot be used.
        """
        if not bindings:
            raise ValueError("At least one hotkey binding is required")
        hotkeys = [(to_global_hotkey(key), callback) for key, callback in bindings]
        self._bindings: dict[str, Callable[[], None]] = {
            hotkey: partial(_call_all, [call for other, call in hotkeys if other == hotkey])
            for hotkey, _ in hotkeys
        }
        self._listener: Any = None

    def start(self) -> None:
        """Begin listening for all bound hotkeys.

        Raises:
            RuntimeError: If the ``pynput`` backend is not installed.
        """
        if not PYNPUT_AVAILABLE:
            raise RuntimeError(
                "Global hotkeys are not available: they require the 'capture' extra."
            )

        self._listener = keyboard.GlobalHotKeys(self._bindings)
        self._listener.start()
        logger.debug("Hotkey listener started for %s", ", ".join(self._bindings))

    def stop(self) -> None:
        """Stop listening for the hotkeys (no-op if not started)."""
        if self._listener is not None:
            self._listener.stop()
            self._listener = None
            logger.debug("Hotkey listener stopped")
