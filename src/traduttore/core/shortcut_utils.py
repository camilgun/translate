"""
Shared keyboard shortcut utilities.
Extracted here so both hotkey.py and menu_bar.py can import them.
"""

from __future__ import annotations

_MOD_SYMBOLS = {
    "cmd": "⌘",
    "ctrl": "⌃",
    "shift": "⇧",
    "alt": "⌥",
}

_KEY_SYMBOLS = {
    "return": "↩",
    "space": "Space",
    "delete": "⌫",
    "tab": "⇥",
    "escape": "⎋",
    "up": "↑",
    "down": "↓",
    "left": "←",
    "right": "→",
}


def shortcut_to_symbols(shortcut_str: str) -> str:
    """Convert 'cmd+return' → '⌘↩', 'ctrl+t' → '⌃T', etc."""
    if not shortcut_str:
        return ""
    parts = [p.strip().lower() for p in shortcut_str.split("+")]
    result = ""
    for part in parts:
        if part in _MOD_SYMBOLS:
            result += _MOD_SYMBOLS[part]
        elif part in _KEY_SYMBOLS:
            result += _KEY_SYMBOLS[part]
        else:
            result += part.upper()
    return result


def event_to_shortcut_str(event) -> str:
    """Convert an NSEvent to a shortcut string like 'cmd+return'."""
    from AppKit import (
        NSEventModifierFlagCommand, NSEventModifierFlagControl,
        NSEventModifierFlagShift, NSEventModifierFlagOption,
    )
    mods = event.modifierFlags()
    parts = []
    if mods & NSEventModifierFlagCommand:
        parts.append("cmd")
    if mods & NSEventModifierFlagControl:
        parts.append("ctrl")
    if mods & NSEventModifierFlagShift:
        parts.append("shift")
    if mods & NSEventModifierFlagOption:
        parts.append("alt")

    chars = event.charactersIgnoringModifiers()
    if chars:
        ch = chars[0]
        name = _char_to_key_name(ch)
        parts.append(name)

    return "+".join(parts)


def _char_to_key_name(ch: str) -> str:
    _map = {
        "\r": "return",
        " ": "space",
        "\x7f": "delete",
        "\t": "tab",
        "\x1b": "escape",
    }
    return _map.get(ch, ch.lower())


def parse_shortcut(shortcut_str: str) -> tuple[str, int]:
    """
    Parse 'cmd+return', 'ctrl+t', etc. into (key_char, modifier_mask).
    Returns values for matching against NSEvent modifierFlags/characters.
    """
    from AppKit import (
        NSEventModifierFlagCommand, NSEventModifierFlagControl,
        NSEventModifierFlagShift, NSEventModifierFlagOption,
    )
    _MOD_FLAGS = {
        "cmd": NSEventModifierFlagCommand,
        "ctrl": NSEventModifierFlagControl,
        "shift": NSEventModifierFlagShift,
        "alt": NSEventModifierFlagOption,
    }
    _KEY_CHARS = {
        "return": "\r",
        "space": " ",
        "delete": "\x7f",
        "tab": "\t",
        "escape": "\x1b",
    }

    parts = [p.strip().lower() for p in shortcut_str.split("+")]
    mask = 0
    key_char = ""
    for part in parts:
        if part in _MOD_FLAGS:
            mask |= _MOD_FLAGS[part]
        elif part in _KEY_CHARS:
            key_char = _KEY_CHARS[part]
        else:
            key_char = part  # single letter or unknown key

    return key_char, mask
