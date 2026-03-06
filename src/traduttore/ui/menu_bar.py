"""
MenuBarController — NSStatusItem + settings NSPopover.

The status item title shows the active language pair (e.g. "IT→EN").
Clicking it toggles a popover with all translation settings.
"""

from __future__ import annotations

import objc
from AppKit import (
    NSObject, NSApplication, NSPopover, NSViewController, NSView,
    NSButton, NSButtonTypeSwitch, NSTextField, NSPopUpButton,
    NSFont, NSColor, NSMakeRect, NSBox,
    NSPopoverBehaviorTransient, NSBezelStyleRounded,
    NSStatusBar, NSVariableStatusItemLength,
    NSPanel, NSBackingStoreBuffered, NSWindowStyleMaskTitled,
    NSWindowStyleMaskClosable, NSFloatingWindowLevel, NSScreen,
)
from Foundation import NSMakeSize

from traduttore.config import AppConfig, save as save_config
from traduttore.core.shortcut_utils import shortcut_to_symbols, event_to_shortcut_str


LANGUAGES = [
    "Italian", "English", "French", "German", "Spanish", "Portuguese",
    "Japanese", "Chinese (Simplified)", "Chinese (Traditional)", "Korean",
    "Arabic", "Russian", "Dutch", "Polish", "Turkish",
]

TONE_PRESETS = ["Formal", "Casual", "Technical", "Literary", "Custom"]

_W = 340
_H = 420
_MARGIN = 12


def _model_display_name(model_name: str) -> str:
    if "35B" in model_name:
        return "Qwen3.5-35B (MoE)"
    if "9B" in model_name:
        return "Qwen3.5-9B"
    if "0.8B" in model_name:
        return "Qwen3.5-0.8B"
    return model_name


class ShortcutRecorderView(NSView):
    @objc.python_method
    def setup_owner(self, owner) -> None:
        self._owner = owner

    def acceptsFirstResponder(self) -> bool:
        return True

    def becomeFirstResponder(self) -> bool:
        return True

    def keyDown_(self, event) -> None:
        shortcut_str = event_to_shortcut_str(event)
        if shortcut_str:
            self._owner._finish_shortcut_recording(shortcut_str)


class MenuBarController(NSObject):
    """
    Manages the NSStatusItem and its settings popover.

    Usage:
        ctrl = MenuBarController.alloc().init()
        ctrl.setup(config, model_manager, models, hotkey_manager, on_config_changed)
    """

    @objc.python_method
    def setup(self, config: AppConfig, model_manager, models: list,
              hotkey_manager=None, on_config_changed=None) -> None:
        self._config = config
        self._model_manager = model_manager
        self._models = models
        self._hotkey_manager = hotkey_manager
        self._on_config_changed = on_config_changed
        self._popover = None
        self._recording = False
        self._closing_for_shortcut_recorder = False
        self._shortcut_panel = None
        self._shortcut_recorder_view = None

        status_bar = NSStatusBar.systemStatusBar()
        self._status_item = status_bar.statusItemWithLength_(
            NSVariableStatusItemLength)
        btn = self._status_item.button()
        btn.setTarget_(self)
        btn.setAction_("onStatusItemClicked:")
        self.update_title()

    @objc.python_method
    def update_title(self) -> None:
        src = self._config.source_lang[:2].upper()
        tgt = self._config.target_lang[:2].upper()
        arrow = "↔" if self._config.auto_detect_lang else "→"
        self._status_item.button().setTitle_(f"{src}{arrow}{tgt}")

    # ── Status item click ─────────────────────────────────────────────────────

    def onStatusItemClicked_(self, sender) -> None:
        if self._popover is None:
            self._popover = self._build_popover()

        if self._popover.isShown():
            self._popover.performClose_(sender)
        else:
            self._popover.showRelativeToRect_ofView_preferredEdge_(
                sender.bounds(), sender, 3)  # NSMaxYEdge → below menu bar

    # ── Popover construction ──────────────────────────────────────────────────

    @objc.python_method
    def _build_popover(self) -> NSPopover:
        popover = NSPopover.alloc().init()
        popover.setBehavior_(NSPopoverBehaviorTransient)
        popover.setDelegate_(self)

        content = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, _W, _H))
        y = _H - _MARGIN

        # ── Title ──────────────────────────────────────────────────────────
        y -= 24
        title = _label("Traduttore", 13.0, bold=True)
        title.setFrame_(NSMakeRect(_MARGIN, y, _W - 2 * _MARGIN, 20))
        content.addSubview_(title)

        y -= 14
        content.addSubview_(_sep(_W - 2 * _MARGIN, y))

        # ── Lingue ─────────────────────────────────────────────────────────
        y -= 22
        lbl = _label("Lingue", 11.0)
        lbl.setTextColor_(NSColor.secondaryLabelColor())
        lbl.setFrame_(NSMakeRect(_MARGIN, y, 80, 16))
        content.addSubview_(lbl)

        y -= 30
        # Source language popup
        src_p = NSPopUpButton.alloc().initWithFrame_(
            NSMakeRect(_MARGIN, y, 128, 24))
        _fill_popup(src_p, LANGUAGES, self._config.source_lang)
        src_p.setTarget_(self)
        src_p.setAction_("onSourceLangChanged:")
        self._src_popup = src_p
        content.addSubview_(src_p)

        # Swap button
        swap = NSButton.alloc().initWithFrame_(
            NSMakeRect(_MARGIN + 134, y - 2, 36, 28))
        swap.setTitle_("⇄")
        swap.setBezelStyle_(NSBezelStyleRounded)
        swap.setTarget_(self)
        swap.setAction_("onSwap:")
        content.addSubview_(swap)

        # Target language popup
        tgt_p = NSPopUpButton.alloc().initWithFrame_(
            NSMakeRect(_MARGIN + 176, y, 128, 24))
        _fill_popup(tgt_p, LANGUAGES, self._config.target_lang)
        tgt_p.setTarget_(self)
        tgt_p.setAction_("onTargetLangChanged:")
        self._tgt_popup = tgt_p
        content.addSubview_(tgt_p)

        # Auto-detect checkbox
        y -= 30
        auto_chk = NSButton.alloc().initWithFrame_(
            NSMakeRect(_MARGIN, y, _W - 2 * _MARGIN, 22))
        auto_chk.setButtonType_(NSButtonTypeSwitch)
        auto_chk.setTitle_("Rileva lingua automaticamente")
        auto_chk.setState_(1 if self._config.auto_detect_lang else 0)
        auto_chk.setTarget_(self)
        auto_chk.setAction_("onAutoDetectChanged:")
        content.addSubview_(auto_chk)

        y -= 16
        content.addSubview_(_sep(_W - 2 * _MARGIN, y))

        # ── Modalità ───────────────────────────────────────────────────────
        y -= 30
        content.addSubview_(_inline_label("Modalità", y))
        mode_p = NSPopUpButton.alloc().initWithFrame_(
            NSMakeRect(_MARGIN + 90, y, 150, 24))
        mode_p.removeAllItems()
        mode_p.addItemWithTitle_("Literal")
        mode_p.addItemWithTitle_("Enhanced")
        mode_p.selectItemWithTitle_(
            "Literal" if self._config.translation_mode == "literal" else "Enhanced")
        mode_p.setTarget_(self)
        mode_p.setAction_("onModeChanged:")
        self._mode_popup = mode_p
        content.addSubview_(mode_p)

        # ── Tono ───────────────────────────────────────────────────────────
        y -= 32
        self._tone_lbl = _inline_label("Tono", y)
        content.addSubview_(self._tone_lbl)
        tone_p = NSPopUpButton.alloc().initWithFrame_(
            NSMakeRect(_MARGIN + 90, y, 150, 24))
        _fill_popup(tone_p, TONE_PRESETS, self._config.selected_tone)
        tone_p.setTarget_(self)
        tone_p.setAction_("onToneChanged:")
        self._tone_popup = tone_p
        content.addSubview_(tone_p)

        # Custom tone text field (shown only when "Custom" tone is selected)
        y -= 30
        self._custom_tone_field = NSTextField.alloc().initWithFrame_(
            NSMakeRect(_MARGIN + 90, y, 220, 22))
        self._custom_tone_field.setPlaceholderString_("Descrivi il tono…")
        self._custom_tone_field.setStringValue_(self._config.custom_tone)
        self._custom_tone_field.setTarget_(self)
        self._custom_tone_field.setAction_("onCustomToneChanged:")
        content.addSubview_(self._custom_tone_field)

        # Apply initial tone-related visibility
        is_literal = self._config.translation_mode == "literal"
        is_custom_tone = self._config.selected_tone == "Custom"
        self._tone_lbl.setHidden_(is_literal)
        self._tone_popup.setHidden_(is_literal)
        self._custom_tone_field.setHidden_(is_literal or not is_custom_tone)

        if is_literal:
            y += 30  # reclaim space when tone row is hidden
        if is_literal or not is_custom_tone:
            y += 30  # reclaim space when custom tone field is hidden

        y -= 16
        content.addSubview_(_sep(_W - 2 * _MARGIN, y))

        # ── Modello ────────────────────────────────────────────────────────
        y -= 30
        content.addSubview_(_inline_label("Modello", y))
        model_p = NSPopUpButton.alloc().initWithFrame_(
            NSMakeRect(_MARGIN + 90, y, _W - _MARGIN - 90 - _MARGIN, 24))
        model_p.removeAllItems()
        if self._models:
            for m in self._models:
                model_p.addItemWithTitle_(_model_display_name(m.name))
            selected_idx = next(
                (i for i, m in enumerate(self._models)
                 if m.name == self._config.selected_model), 0)
            model_p.selectItemAtIndex_(selected_idx)
        else:
            model_p.addItemWithTitle_("Nessun modello trovato")
            model_p.setEnabled_(False)
        model_p.setTarget_(self)
        model_p.setAction_("onModelChanged:")
        self._model_popup = model_p
        content.addSubview_(model_p)

        y -= 16
        content.addSubview_(_sep(_W - 2 * _MARGIN, y))

        # ── Scorciatoia ────────────────────────────────────────────────────
        y -= 22
        sc_hdr = _label("Scorciatoia", 11.0)
        sc_hdr.setTextColor_(NSColor.secondaryLabelColor())
        sc_hdr.setFrame_(NSMakeRect(_MARGIN, y, 100, 16))
        content.addSubview_(sc_hdr)

        y -= 30
        self._sc_field = NSTextField.alloc().initWithFrame_(
            NSMakeRect(_MARGIN, y, 150, 24))
        self._sc_field.setEditable_(False)
        self._sc_field.setStringValue_(
            shortcut_to_symbols(self._config.translate_shortcut))
        content.addSubview_(self._sc_field)

        self._record_btn = NSButton.alloc().initWithFrame_(
            NSMakeRect(_MARGIN + 158, y, 80, 24))
        self._record_btn.setTitle_("Registra")
        self._record_btn.setBezelStyle_(NSBezelStyleRounded)
        self._record_btn.setTarget_(self)
        self._record_btn.setAction_("onRecord:")
        content.addSubview_(self._record_btn)

        y -= 16
        content.addSubview_(_sep(_W - 2 * _MARGIN, y))

        # ── Quit ───────────────────────────────────────────────────────────
        quit_btn = NSButton.alloc().initWithFrame_(
            NSMakeRect(_MARGIN, 10, 100, 26))
        quit_btn.setTitle_("Esci")
        quit_btn.setBezelStyle_(NSBezelStyleRounded)
        quit_btn.setTarget_(self)
        quit_btn.setAction_("onQuit:")
        content.addSubview_(quit_btn)

        # ── Wire up popover ────────────────────────────────────────────────
        # Adjust H to actual y usage
        actual_h = _H
        vc = NSViewController.alloc().init()
        vc.setView_(content)
        popover.setContentViewController_(vc)
        popover.setContentSize_(NSMakeSize(_W, actual_h))
        return popover

    # ── Actions ───────────────────────────────────────────────────────────────

    def onSourceLangChanged_(self, sender) -> None:
        self._config.source_lang = str(sender.titleOfSelectedItem())
        self._save_and_notify()
        self.update_title()

    def onTargetLangChanged_(self, sender) -> None:
        self._config.target_lang = str(sender.titleOfSelectedItem())
        self._save_and_notify()
        self.update_title()

    def onSwap_(self, sender) -> None:
        self._config.source_lang, self._config.target_lang = (
            self._config.target_lang, self._config.source_lang)
        _fill_popup(self._src_popup, LANGUAGES, self._config.source_lang)
        _fill_popup(self._tgt_popup, LANGUAGES, self._config.target_lang)
        self._save_and_notify()
        self.update_title()

    def onAutoDetectChanged_(self, sender) -> None:
        self._config.auto_detect_lang = bool(sender.state())
        self._save_and_notify()
        self.update_title()

    def onModeChanged_(self, sender) -> None:
        self._config.translation_mode = (
            "literal" if sender.titleOfSelectedItem() == "Literal" else "enhanced")
        is_literal = self._config.translation_mode == "literal"
        self._tone_lbl.setHidden_(is_literal)
        self._tone_popup.setHidden_(is_literal)
        is_custom = self._config.selected_tone == "Custom"
        self._custom_tone_field.setHidden_(is_literal or not is_custom)
        self._save_and_notify()

    def onToneChanged_(self, sender) -> None:
        self._config.selected_tone = str(sender.titleOfSelectedItem())
        is_custom = self._config.selected_tone == "Custom"
        self._custom_tone_field.setHidden_(not is_custom)
        self._save_and_notify()

    def onCustomToneChanged_(self, sender) -> None:
        self._config.custom_tone = str(sender.stringValue())
        self._save_and_notify()

    def onModelChanged_(self, sender) -> None:
        idx = sender.indexOfSelectedItem()
        if 0 <= idx < len(self._models):
            self._config.selected_model = self._models[idx].name
            self._save_and_notify()

    def onRecord_(self, sender) -> None:
        if self._recording:
            self._cancel_shortcut_recording()
            return
        self._recording = True
        self._record_btn.setTitle_("Annulla")
        self._sc_field.setStringValue_("…")
        if self._hotkey_manager:
            self._hotkey_manager.pause()

        self._closing_for_shortcut_recorder = True
        if self._popover and self._popover.isShown():
            self._popover.performClose_(sender)
        self._show_shortcut_recorder()

    @objc.python_method
    def _finish_shortcut_recording(self, shortcut_str: str) -> None:
        if not self._recording:
            return
        if shortcut_str == "escape":
            self._cancel_shortcut_recording()
            return

        self._hide_shortcut_recorder()
        self._recording = False
        self._record_btn.setTitle_("Registra")

        self._sc_field.setStringValue_(shortcut_to_symbols(shortcut_str))
        self._config.translate_shortcut = shortcut_str

        if self._hotkey_manager:
            self._hotkey_manager.resume()
            self._hotkey_manager.update_shortcut(shortcut_str)

        self._save_and_notify()

    @objc.python_method
    def _cancel_shortcut_recording(self) -> None:
        if not self._recording:
            return

        self._hide_shortcut_recorder()
        self._recording = False
        self._record_btn.setTitle_("Registra")
        self._sc_field.setStringValue_(
            shortcut_to_symbols(self._config.translate_shortcut))

        if self._hotkey_manager:
            self._hotkey_manager.resume()

    @objc.python_method
    def _show_shortcut_recorder(self) -> None:
        if self._shortcut_panel is None:
            self._shortcut_panel = self._build_shortcut_panel()

        self._shortcut_hint.setStringValue_("Premi la nuova scorciatoia")
        self._shortcut_current.setStringValue_(
            f"Attuale: {shortcut_to_symbols(self._config.translate_shortcut)}")

        app = NSApplication.sharedApplication()
        app.activateIgnoringOtherApps_(True)
        self._shortcut_panel.makeKeyAndOrderFront_(None)
        self._shortcut_panel.orderFrontRegardless()
        self._shortcut_panel.makeFirstResponder_(self._shortcut_recorder_view)

    @objc.python_method
    def _hide_shortcut_recorder(self) -> None:
        if self._shortcut_panel is not None:
            self._shortcut_panel.orderOut_(None)

    @objc.python_method
    def _build_shortcut_panel(self) -> NSPanel:
        panel_w = 360
        panel_h = 140

        screen = NSScreen.mainScreen()
        screen_rect = screen.visibleFrame() if screen else NSMakeRect(0, 0, 1440, 900)
        x = screen_rect.origin.x + (screen_rect.size.width - panel_w) / 2
        y = screen_rect.origin.y + (screen_rect.size.height - panel_h) / 2

        panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, panel_w, panel_h),
            NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered,
            False,
        )
        panel.setTitle_("Registra scorciatoia")
        panel.setLevel_(NSFloatingWindowLevel)
        panel.setHidesOnDeactivate_(False)
        panel.setDelegate_(self)

        content = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, panel_w, panel_h))

        hint = _label("Premi la nuova scorciatoia", 13.0, bold=True)
        hint.setFrame_(NSMakeRect(20, 88, panel_w - 40, 20))
        content.addSubview_(hint)
        self._shortcut_hint = hint

        sub = _label("Premi Esc per annullare", 12.0)
        sub.setTextColor_(NSColor.secondaryLabelColor())
        sub.setFrame_(NSMakeRect(20, 62, panel_w - 40, 18))
        content.addSubview_(sub)

        current = _label("", 12.0)
        current.setFrame_(NSMakeRect(20, 40, panel_w - 40, 18))
        current.setTextColor_(NSColor.secondaryLabelColor())
        content.addSubview_(current)
        self._shortcut_current = current

        cancel_btn = NSButton.alloc().initWithFrame_(NSMakeRect(panel_w - 96, 10, 76, 28))
        cancel_btn.setTitle_("Annulla")
        cancel_btn.setBezelStyle_(NSBezelStyleRounded)
        cancel_btn.setTarget_(self)
        cancel_btn.setAction_("onCancelShortcutRecording:")
        content.addSubview_(cancel_btn)

        recorder = ShortcutRecorderView.alloc().initWithFrame_(
            NSMakeRect(20, 10, panel_w - 120, 28))
        recorder.setup_owner(self)
        content.addSubview_(recorder)
        self._shortcut_recorder_view = recorder

        panel.setContentView_(content)
        return panel

    def onCancelShortcutRecording_(self, sender) -> None:
        self._cancel_shortcut_recording()

    def popoverDidClose_(self, notification) -> None:
        if self._closing_for_shortcut_recorder:
            self._closing_for_shortcut_recorder = False
            return
        self._cancel_shortcut_recording()

    def windowWillClose_(self, notification) -> None:
        if notification.object() == self._shortcut_panel:
            self._cancel_shortcut_recording()

    def onQuit_(self, sender) -> None:
        NSApplication.sharedApplication().terminate_(None)

    # ── Helpers ───────────────────────────────────────────────────────────────

    @objc.python_method
    def _save_and_notify(self) -> None:
        save_config(self._config)
        if self._on_config_changed:
            self._on_config_changed(self._config)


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


def _inline_label(text: str, y: float) -> NSTextField:
    """Right-aligned label for a two-column row."""
    lbl = _label(text, 12.0)
    lbl.setFrame_(NSMakeRect(_MARGIN, y + 3, 82, 18))
    lbl.setAlignment_(1)  # NSTextAlignmentRight
    return lbl


def _sep(width: float, y: float) -> NSBox:
    sep = NSBox.alloc().initWithFrame_(NSMakeRect(_MARGIN, y, width, 1))
    sep.setBoxType_(2)  # NSBoxSeparator
    return sep


def _fill_popup(popup: NSPopUpButton, items: list[str], selected: str) -> None:
    popup.removeAllItems()
    for item in items:
        popup.addItemWithTitle_(item)
    popup.selectItemWithTitle_(selected)
