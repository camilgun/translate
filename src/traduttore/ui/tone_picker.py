"""
TonePicker — NSPopover with radio buttons for translation tone selection.

Appears when the user clicks the Tone toolbar button in Enhanced mode.
"""

from __future__ import annotations

import objc
from AppKit import (
    NSObject, NSPopover, NSViewController, NSView,
    NSButton, NSButtonTypeRadio, NSTextField,
    NSFont, NSColor, NSMakeRect,
    NSPopoverBehaviorTransient,
)
from Foundation import NSMakeSize


TONE_PRESETS = ["Formal", "Casual", "Technical", "Literary", "Custom"]

_POPOVER_W = 220
_POPOVER_H = 210


class TonePicker(NSObject):
    """
    Manages a transient NSPopover for tone selection.

    Usage:
        picker = TonePicker.alloc().init()
        picker.show_relativeTo_view_config_onApply_(rect, view, config, callback)
    """

    @objc.python_method
    def show(self, relative_rect, view, config, on_apply=None) -> None:
        """
        Show the popover anchored to relative_rect of view.

        on_apply(tone: str, custom_tone: str) called when user clicks Apply.
        """
        self._config = config
        self._on_apply = on_apply
        self._popover = self._build_popover()
        self._popover.showRelativeToRect_ofView_preferredEdge_(
            relative_rect, view, 3)  # NSRectEdgeMaxY = 3 (below the button)

    @objc.python_method
    def _build_popover(self) -> NSPopover:
        popover = NSPopover.alloc().init()
        popover.setBehavior_(NSPopoverBehaviorTransient)

        content_view = NSView.alloc().initWithFrame_(
            NSMakeRect(0, 0, _POPOVER_W, _POPOVER_H))

        # Title label
        title = _make_label("Translation Tone", 13.0, bold=True)
        title.setFrame_(NSMakeRect(12, _POPOVER_H - 30, _POPOVER_W - 24, 20))
        content_view.addSubview_(title)

        # Radio buttons for each preset
        self._radio_buttons: list[NSButton] = []
        self._custom_field: NSTextField | None = None

        for i, preset in enumerate(TONE_PRESETS):
            y = _POPOVER_H - 58 - i * 28
            radio = NSButton.alloc().initWithFrame_(
                NSMakeRect(16, y, _POPOVER_W - 32, 22))
            radio.setButtonType_(NSButtonTypeRadio)
            radio.setTitle_(preset)
            radio.setTag_(i)
            radio.setTarget_(self)
            radio.setAction_("onRadioChanged:")
            if preset == self._config.selected_tone or (
                    preset == "Custom" and self._config.selected_tone == "Custom"):
                radio.setState_(1)
            else:
                radio.setState_(0)
            content_view.addSubview_(radio)
            self._radio_buttons.append(radio)

            if preset == "Custom":
                self._custom_field = NSTextField.alloc().initWithFrame_(
                    NSMakeRect(36, y - 26, _POPOVER_W - 52, 22))
                self._custom_field.setPlaceholderString_("e.g. Playful, Academic…")
                self._custom_field.setStringValue_(self._config.custom_tone or "")
                self._custom_field.setEnabled_(self._config.selected_tone == "Custom")
                content_view.addSubview_(self._custom_field)

        # Apply button
        apply_btn = NSButton.alloc().initWithFrame_(
            NSMakeRect(_POPOVER_W - 80, 10, 68, 28))
        apply_btn.setTitle_("Apply")
        apply_btn.setBezelStyle_(1)   # NSBezelStyleRounded
        apply_btn.setTarget_(self)
        apply_btn.setAction_("onApply:")
        apply_btn.setKeyEquivalent_("\r")
        content_view.addSubview_(apply_btn)

        # Wire up the view controller
        vc = NSViewController.alloc().init()
        vc.setView_(content_view)
        popover.setContentViewController_(vc)
        popover.setContentSize_(NSMakeSize(_POPOVER_W, _POPOVER_H))

        # Pre-select current tone radio
        self._update_radio_for_tone(self._config.selected_tone)

        return popover

    def onRadioChanged_(self, sender) -> None:
        idx = sender.tag()
        if 0 <= idx < len(TONE_PRESETS):
            selected = TONE_PRESETS[idx]
            self._update_radio_for_tone(selected)
            if self._custom_field:
                self._custom_field.setEnabled_(selected == "Custom")

    @objc.python_method
    def _update_radio_for_tone(self, tone: str) -> None:
        for i, btn in enumerate(self._radio_buttons):
            btn.setState_(1 if TONE_PRESETS[i] == tone else 0)

    def onApply_(self, sender) -> None:
        # Find selected tone
        selected = "Formal"
        for i, btn in enumerate(self._radio_buttons):
            if btn.state() == 1:
                selected = TONE_PRESETS[i]
                break

        custom = ""
        if self._custom_field and selected == "Custom":
            custom = str(self._custom_field.stringValue())

        self._config.selected_tone = selected
        self._config.custom_tone = custom

        if self._on_apply:
            self._on_apply(selected, custom)

        self._popover.close()


def _make_label(text: str, size: float = 12.0, bold: bool = False) -> NSTextField:
    label = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 100, 20))
    label.setEditable_(False)
    label.setBezeled_(False)
    label.setDrawsBackground_(False)
    label.setStringValue_(text)
    if bold:
        label.setFont_(NSFont.boldSystemFontOfSize_(size))
    else:
        label.setFont_(NSFont.systemFontOfSize_(size))
    return label
