"""
SettingsPanel — NSPopover with user-configurable preferences.

Contains:
  - Keyboard shortcut recorder
  - Auto-translate on paste toggle
  - Model search paths list
"""

from __future__ import annotations

import objc
from AppKit import (
    NSObject, NSPopover, NSViewController, NSView,
    NSButton, NSButtonTypeSwitch, NSTextField, NSScrollView,
    NSTableView, NSTableColumn, NSFont, NSColor, NSMakeRect,
    NSPopoverBehaviorTransient, NSBezelStyleRounded,
    NSEventModifierFlagCommand, NSEventModifierFlagControl,
    NSEventModifierFlagShift, NSEventModifierFlagOption,
)
from Foundation import NSMakeSize

from traduttore.config import AppConfig, save as save_config


_POPOVER_W = 340
_POPOVER_H = 280


class SettingsPanel(NSObject):
    """
    Manages a transient NSPopover for app settings.

    Usage:
        panel = SettingsPanel.alloc().init()
        panel.show_view_config_onSave_(view, config, callback)
    """

    @objc.python_method
    def show(self, view, config: AppConfig, on_save=None) -> None:
        """
        Show the settings popover anchored to view.

        on_save(config) is called when the user clicks Save.
        """
        self._config = config
        self._on_save = on_save
        self._recording = False
        self._popover = self._build_popover()
        self._popover.showRelativeToRect_ofView_preferredEdge_(
            view.bounds(), view, 3)  # NSRectEdgeMaxY = below

    @objc.python_method
    def _build_popover(self) -> NSPopover:
        popover = NSPopover.alloc().init()
        popover.setBehavior_(NSPopoverBehaviorTransient)

        content = NSView.alloc().initWithFrame_(
            NSMakeRect(0, 0, _POPOVER_W, _POPOVER_H))

        y = _POPOVER_H - 12

        # ── Title ──────────────────────────────────────────────────────────
        y -= 22
        title_lbl = _label("Settings", 13.0, bold=True)
        title_lbl.setFrame_(NSMakeRect(12, y, _POPOVER_W - 24, 20))
        content.addSubview_(title_lbl)

        # ── Keyboard shortcut ─────────────────────────────────────────────
        y -= 30
        sc_lbl = _label("Translation shortcut", 11.0)
        sc_lbl.setTextColor_(NSColor.secondaryLabelColor())
        sc_lbl.setFrame_(NSMakeRect(12, y, 160, 18))
        content.addSubview_(sc_lbl)

        y -= 28
        self._shortcut_field = NSTextField.alloc().initWithFrame_(
            NSMakeRect(12, y, 180, 24))
        self._shortcut_field.setEditable_(False)
        self._shortcut_field.setStringValue_(
            _shortcut_to_symbols(self._config.translate_shortcut))
        content.addSubview_(self._shortcut_field)

        record_btn = NSButton.alloc().initWithFrame_(
            NSMakeRect(196, y, 72, 24))
        record_btn.setTitle_("Record")
        record_btn.setBezelStyle_(NSBezelStyleRounded)
        record_btn.setTarget_(self)
        record_btn.setAction_("onRecord:")
        self._record_btn = record_btn
        content.addSubview_(record_btn)

        # ── Separator ─────────────────────────────────────────────────────
        y -= 14
        sep = _separator(_POPOVER_W - 24, y)
        content.addSubview_(sep)

        # ── Auto-translate on paste ───────────────────────────────────────
        y -= 28
        self._auto_toggle = NSButton.alloc().initWithFrame_(
            NSMakeRect(12, y, _POPOVER_W - 24, 22))
        self._auto_toggle.setButtonType_(NSButtonTypeSwitch)
        self._auto_toggle.setTitle_("Auto-translate on paste")
        self._auto_toggle.setState_(1 if self._config.auto_translate_on_paste else 0)
        content.addSubview_(self._auto_toggle)

        # ── Separator ─────────────────────────────────────────────────────
        y -= 14
        sep2 = _separator(_POPOVER_W - 24, y)
        content.addSubview_(sep2)

        # ── Model search paths ────────────────────────────────────────────
        y -= 22
        paths_lbl = _label("Model search paths", 11.0)
        paths_lbl.setTextColor_(NSColor.secondaryLabelColor())
        paths_lbl.setFrame_(NSMakeRect(12, y, 200, 18))
        content.addSubview_(paths_lbl)

        y -= 56
        paths_area = NSScrollView.alloc().initWithFrame_(
            NSMakeRect(12, y, _POPOVER_W - 24, 50))
        paths_area.setHasVerticalScroller_(True)
        paths_area.setBorderType_(2)  # NSBezelBorder

        self._paths_view = NSTextField.alloc().initWithFrame_(
            NSMakeRect(0, 0, _POPOVER_W - 24, 50))
        self._paths_view.setEditable_(False)
        self._paths_view.setBezeled_(False)
        self._paths_view.setDrawsBackground_(False)
        self._paths_view.setFont_(NSFont.monospacedSystemFontOfSize_weight_(
            10.0, 0.0))
        self._paths_view.setStringValue_(
            "\n".join(self._config.model_search_paths))
        paths_area.setDocumentView_(self._paths_view)
        content.addSubview_(paths_area)

        # ── Save / Close buttons ──────────────────────────────────────────
        save_btn = NSButton.alloc().initWithFrame_(
            NSMakeRect(_POPOVER_W - 80, 10, 68, 28))
        save_btn.setTitle_("Save")
        save_btn.setBezelStyle_(NSBezelStyleRounded)
        save_btn.setKeyEquivalent_("\r")
        save_btn.setTarget_(self)
        save_btn.setAction_("onSave:")
        content.addSubview_(save_btn)

        close_btn = NSButton.alloc().initWithFrame_(
            NSMakeRect(_POPOVER_W - 156, 10, 68, 28))
        close_btn.setTitle_("Close")
        close_btn.setBezelStyle_(NSBezelStyleRounded)
        close_btn.setKeyEquivalent_("\x1b")  # Escape
        close_btn.setTarget_(self)
        close_btn.setAction_("onClose:")
        content.addSubview_(close_btn)

        vc = NSViewController.alloc().init()
        vc.setView_(content)
        popover.setContentViewController_(vc)
        popover.setContentSize_(NSMakeSize(_POPOVER_W, _POPOVER_H))

        return popover

    def onRecord_(self, sender) -> None:
        """Enter key-capture mode: next key combo pressed becomes the shortcut."""
        if self._recording:
            return
        self._recording = True
        self._record_btn.setTitle_("Press keys…")
        self._record_btn.setEnabled_(False)
        self._shortcut_field.setStringValue_("…")

        # Install a local event monitor for the next key event
        from AppKit import NSEvent, NSEventMaskKeyDown
        import objc as _objc

        panel_ref = self  # capture for block

        def handler(event):
            panel_ref._captureKeyEvent_(event)
            return None  # consume the event

        self._monitor = NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
            NSEventMaskKeyDown, handler)

    def _captureKeyEvent_(self, event) -> None:
        """Called with the first keyDown event after clicking Record."""
        from AppKit import NSEvent
        NSEvent.removeMonitor_(self._monitor)
        self._monitor = None
        self._recording = False
        self._record_btn.setTitle_("Record")
        self._record_btn.setEnabled_(True)

        key_code = event.keyCode()
        modifiers = event.modifierFlags()
        shortcut_str = _event_to_shortcut_str(event)
        symbols = _shortcut_to_symbols(shortcut_str)

        self._shortcut_field.setStringValue_(symbols)
        self._pending_shortcut = shortcut_str

    def onSave_(self, sender) -> None:
        self._config.auto_translate_on_paste = bool(self._auto_toggle.state())

        if hasattr(self, "_pending_shortcut"):
            self._config.translate_shortcut = self._pending_shortcut

        save_config(self._config)

        if self._on_save:
            self._on_save(self._config)

        self._popover.close()

    def onClose_(self, sender) -> None:
        self._popover.close()


# ── Shortcut helpers ──────────────────────────────────────────────────────────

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


def _shortcut_to_symbols(shortcut_str: str) -> str:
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


def _event_to_shortcut_str(event) -> str:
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
    """Convert a character to a key name for the shortcut string."""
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
    Returns values suitable for NSButton.setKeyEquivalent_ / setKeyEquivalentModifierMask_.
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
            key_char = part  # single letter

    return key_char, mask


# ── Layout helpers ────────────────────────────────────────────────────────────

def _label(text: str, size: float = 12.0, bold: bool = False) -> NSTextField:
    lbl = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 100, 20))
    lbl.setEditable_(False)
    lbl.setBezeled_(False)
    lbl.setDrawsBackground_(False)
    lbl.setStringValue_(text)
    lbl.setFont_(
        NSFont.boldSystemFontOfSize_(size) if bold
        else NSFont.systemFontOfSize_(size))
    return lbl


def _separator(width: float, y: float) -> "NSView":
    from AppKit import NSBox
    sep = NSBox.alloc().initWithFrame_(NSMakeRect(12, y, width, 1))
    sep.setBoxType_(2)  # NSBoxSeparator
    return sep
