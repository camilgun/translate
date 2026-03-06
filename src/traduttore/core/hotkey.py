"""
GlobalHotkeyManager — monitors system-wide keyboard events.

Requires Accessibility permissions (System Settings → Privacy → Accessibility).
Uses NSEvent.addGlobalMonitorForEventsMatchingMask_handler_ which fires when
OTHER applications receive keyboard events (not our own app).
"""

from __future__ import annotations

from traduttore.core.shortcut_utils import parse_shortcut


# Mask covering only the four modifier keys we care about
_MOD_MASK = 0  # computed lazily after AppKit is imported


def _relevant_mod_mask() -> int:
    global _MOD_MASK
    if not _MOD_MASK:
        from AppKit import (
            NSEventModifierFlagCommand, NSEventModifierFlagControl,
            NSEventModifierFlagShift, NSEventModifierFlagOption,
        )
        _MOD_MASK = (NSEventModifierFlagCommand | NSEventModifierFlagControl |
                     NSEventModifierFlagShift | NSEventModifierFlagOption)
    return _MOD_MASK


class GlobalHotkeyManager:
    """
    Listens for a configurable key combination system-wide and calls a callback.

    Usage:
        mgr = GlobalHotkeyManager(on_triggered=my_callback)
        mgr.start("cmd+return")
        # ... later ...
        mgr.update_shortcut("ctrl+shift+t")
        mgr.stop()
    """

    def __init__(self, on_triggered) -> None:
        self._callback = on_triggered
        self._monitor = None
        self._key_char: str = "\r"
        self._mod_mask: int = 0
        self._enabled: bool = True  # can be paused during shortcut recording

    def start(self, shortcut_str: str) -> None:
        """Parse the shortcut string and start the global monitor."""
        self._key_char, self._mod_mask = parse_shortcut(shortcut_str)
        self._install_monitor()

    def stop(self) -> None:
        """Remove the global monitor."""
        if self._monitor is not None:
            from AppKit import NSEvent
            NSEvent.removeMonitor_(self._monitor)
            self._monitor = None

    def update_shortcut(self, shortcut_str: str) -> None:
        """Change the hotkey without fully stopping/restarting the monitor."""
        self._key_char, self._mod_mask = parse_shortcut(shortcut_str)

    def pause(self) -> None:
        """Temporarily ignore hotkey events (e.g. while recording a new one)."""
        self._enabled = False

    def resume(self) -> None:
        """Re-enable hotkey event handling."""
        self._enabled = True

    # ── Private ───────────────────────────────────────────────────────────────

    def _install_monitor(self) -> None:
        from AppKit import NSEvent, NSEventMaskKeyDown
        mgr = self  # avoid strong reference cycle through closure

        def handler(event):
            if not mgr._enabled:
                return
            try:
                flags = event.modifierFlags() & _relevant_mod_mask()
                chars = event.charactersIgnoringModifiers() or ""
                if flags == mgr._mod_mask and chars == mgr._key_char:
                    mgr._callback()
            except Exception:
                pass

        self._monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            NSEventMaskKeyDown, handler)
