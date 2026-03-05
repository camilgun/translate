"""
MainWindow — the main translation UI.

Layout (content view, origin bottom-left):
  ┌───────────────────────────────────────────────────────────────────────┐
  │ Toolbar row 1 (h=40): [IT▾] [⇄] [EN▾]  [Literal|Enhanced]  [Tone▾] │  y=480..520
  │ Toolbar row 2 (h=40): [Model▾]                    [⚙ Settings] [⌘↵] │  y=440..480
  ├───────────────────────────────────────────────────────────────────────┤
  │ NSScrollView + NSTextView (editable)                                  │  y=40..440
  │  ┌─────────────────────────────────────────────────────────────────┐  │
  │  │  ⟳ Translating…                                      [Cancel]  │  │ progress overlay, floats above action bar
  │  └─────────────────────────────────────────────────────────────────┘  │
  ├───────────────────────────────────────────────────────────────────────┤
  │ Action bar (h=40): [Copy]  [Show Original]  [Clear]                   │  y=0..40
  └───────────────────────────────────────────────────────────────────────┘
"""

from __future__ import annotations

import objc
import threading

from AppKit import (
    NSObject, NSWindow, NSView, NSScrollView,
    NSTextView, NSButton, NSPopUpButton, NSSegmentedControl,
    NSTextField, NSProgressIndicator, NSMenuItem, NSMenu,
    NSFont, NSColor, NSMakeRect, NSPasteboard, NSPasteboardTypeString,
    NSOperationQueue, NSBackingStoreBuffered,
    NSWindowStyleMaskTitled, NSWindowStyleMaskClosable,
    NSWindowStyleMaskMiniaturizable, NSWindowStyleMaskResizable,
    NSViewWidthSizable, NSViewHeightSizable,
    NSViewMinYMargin, NSViewMaxYMargin, NSViewMinXMargin,
    NSBezelStyleRounded,
)
from Foundation import NSMakeRange, NSMakeSize

from traduttore.config import AppConfig, save as save_config
from traduttore.core.model_manager import ModelManager
from traduttore.core.translator import Translator
from traduttore.ui.model_picker import ModelPicker, display_name
from traduttore.ui.tone_picker import TonePicker
from traduttore.ui.settings_panel import SettingsPanel, parse_shortcut


LANGUAGES = [
    "Italian", "English", "French", "German", "Spanish", "Portuguese",
    "Japanese", "Chinese (Simplified)", "Chinese (Traditional)", "Korean",
    "Arabic", "Russian", "Dutch", "Polish", "Turkish",
]

# Layout constants
_W = 700
_H = 520
_TOOLBAR_ROW_H = 40        # each toolbar row
_TOOLBAR_H = _TOOLBAR_ROW_H * 2   # 80
_ACTION_BAR_H = 40
_TEXT_AREA_H = _H - _TOOLBAR_H - _ACTION_BAR_H   # 400
_PROGRESS_H = 36

# Autoresizing mask shortcuts
_STICK_TOP = NSViewWidthSizable | NSViewMinYMargin        # stays at top
_STICK_BOTTOM = NSViewWidthSizable | NSViewMaxYMargin     # stays at bottom
_FILL_MIDDLE = NSViewWidthSizable | NSViewHeightSizable   # fills remaining
_STICK_RIGHT = NSViewMinXMargin                           # stays on right edge


# ── NSTextView subclass for right-click "Translate" ──────────────────────────

class TranslationTextView(NSTextView):
    """NSTextView with a "Translate" item injected at the top of the context menu."""

    @objc.python_method
    def setMainWindowRef_(self, window) -> None:
        self._main_window_ref = window

    def menuForEvent_(self, event):
        menu = objc.super(TranslationTextView, self).menuForEvent_(event)
        text = str(self.string())
        if text and text.strip():
            item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Translate", "translateAction:", "")
            item.setTarget_(self._main_window_ref)
            menu.insertItem_atIndex_(item, 0)
            menu.insertItem_atIndex_(NSMenuItem.separatorItem(), 1)
        return menu


# ── MainWindow ────────────────────────────────────────────────────────────────

class MainWindow(NSObject):

    def initWithConfig_modelManager_(self, config: AppConfig,
                                     model_manager: ModelManager):
        self = objc.super(MainWindow, self).init()
        if self is None:
            return None

        self._config = config
        self._model_manager = model_manager
        self._translator: Translator | None = None
        self._current_model: str | None = None
        self._original_text: str | None = None
        self._cancelled = False
        self._models = []

        # Sub-components
        self._tone_picker = TonePicker.alloc().init()
        self._settings_panel = SettingsPanel.alloc().init()
        self._model_picker = ModelPicker.alloc().init()

        self._build()
        return self

    def show(self) -> None:
        self._window.makeKeyAndOrderFront_(None)
        self._window.center()

    # ── Build ─────────────────────────────────────────────────────────────────

    def _build(self) -> None:
        style = (NSWindowStyleMaskTitled | NSWindowStyleMaskClosable |
                 NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable)
        self._window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, _W, _H), style, NSBackingStoreBuffered, False)
        self._window.setTitle_("Traduttore")
        self._window.setMinSize_(NSMakeSize(600, 440))

        cv = self._window.contentView()

        self._build_toolbar(cv)
        self._build_text_area(cv)
        self._build_progress_overlay(cv)
        self._build_action_bar(cv)
        self._apply_shortcut(self._config.translate_shortcut)

    # ── Toolbar (two rows) ────────────────────────────────────────────────────

    def _build_toolbar(self, cv: NSView) -> None:
        toolbar = NSView.alloc().initWithFrame_(
            NSMakeRect(0, _ACTION_BAR_H + _TEXT_AREA_H, _W, _TOOLBAR_H))
        toolbar.setAutoresizingMask_(_STICK_TOP)
        cv.addSubview_(toolbar)
        self._toolbar = toolbar

        # Optional subtle separator line at bottom of toolbar
        sep = _make_separator(_W, 0, toolbar)

        # ── Row 1: y=40..68 within toolbar (y_bottom=40) ─────────────────
        R1Y = _TOOLBAR_ROW_H + 6    # 46 — button y_bottom within toolbar
        BH = 28                     # button height

        # Source language
        self._src_popup = _make_popup(LANGUAGES, NSMakeRect(10, R1Y, 84, BH), toolbar)
        self._src_popup.setTarget_(self)
        self._src_popup.setAction_("onSourceLangChanged:")
        _select_popup(self._src_popup, LANGUAGES, self._config.source_lang)

        # Swap button
        swap_btn = _make_button("⇄", NSMakeRect(98, R1Y, 30, BH), toolbar,
                                self, "onSwap:")
        swap_btn.setToolTip_("Swap source and target languages")

        # Target language
        self._tgt_popup = _make_popup(LANGUAGES, NSMakeRect(132, R1Y, 84, BH), toolbar)
        self._tgt_popup.setTarget_(self)
        self._tgt_popup.setAction_("onTargetLangChanged:")
        _select_popup(self._tgt_popup, LANGUAGES, self._config.target_lang)

        # Mode segment
        self._mode_seg = NSSegmentedControl.alloc().initWithFrame_(
            NSMakeRect(238, R1Y, 160, BH))
        self._mode_seg.setSegmentCount_(2)
        self._mode_seg.setLabel_forSegment_("Literal", 0)
        self._mode_seg.setLabel_forSegment_("Enhanced", 1)
        self._mode_seg.setSelectedSegment_(
            0 if self._config.translation_mode == "literal" else 1)
        self._mode_seg.setTarget_(self)
        self._mode_seg.setAction_("onModeChanged:")
        toolbar.addSubview_(self._mode_seg)

        # Tone button (visible only in Enhanced mode)
        self._tone_btn = _make_button(
            f"Tone: {self._config.selected_tone}",
            NSMakeRect(406, R1Y, 116, BH), toolbar, self, "onToneClicked:")
        self._tone_btn.setHidden_(self._config.translation_mode == "literal")

        # ── Row 2: y=6..34 within toolbar ────────────────────────────────
        R2Y = 6

        self._models = self._model_manager.scan()
        self._model_popup = _make_popup([], NSMakeRect(10, R2Y, 150, BH), toolbar)
        self._model_picker.setup(self._model_popup, self._models, self._config,
                                 on_changed=self._on_model_changed)

        # Settings (gear) — right-anchored
        self._settings_btn = _make_button(
            "⚙", NSMakeRect(_W - 38, R2Y, 28, BH), toolbar, self, "onSettingsClicked:")
        self._settings_btn.setToolTip_("Settings")
        self._settings_btn.setAutoresizingMask_(_STICK_RIGHT)

        # Translate button — right-anchored, key equivalent set later
        self._translate_btn = _make_button(
            "⌘↵ Translate", NSMakeRect(_W - 148, R2Y, 106, BH), toolbar,
            self, "onTranslate:")
        self._translate_btn.setAutoresizingMask_(_STICK_RIGHT)

    # ── Text area ─────────────────────────────────────────────────────────────

    def _build_text_area(self, cv: NSView) -> None:
        scroll = NSScrollView.alloc().initWithFrame_(
            NSMakeRect(0, _ACTION_BAR_H, _W, _TEXT_AREA_H))
        scroll.setHasVerticalScroller_(True)
        scroll.setHasHorizontalScroller_(False)
        scroll.setAutoresizingMask_(_FILL_MIDDLE)
        scroll.setDrawsBackground_(True)

        # NSTextView fills the clip view
        clip_h = _TEXT_AREA_H  # approximate; resizes automatically
        tv = TranslationTextView.alloc().initWithFrame_(
            NSMakeRect(0, 0, _W, clip_h))
        tv.setMinSize_(NSMakeSize(0, clip_h))
        tv.setMaxSize_(NSMakeSize(1e8, 1e8))
        tv.setVerticallyResizable_(True)
        tv.setHorizontallyResizable_(False)
        tv.setAutoresizingMask_(NSViewWidthSizable)
        tv.textContainer().setWidthTracksTextView_(True)
        tv.setFont_(NSFont.systemFontOfSize_(14.0))
        tv.setEditable_(True)
        tv.setSelectable_(True)
        tv.setRichText_(False)
        tv.setTextContainerInset_(NSMakeSize(8, 8))
        tv.setDelegate_(self)
        tv.setMainWindowRef_(self)   # type: ignore[attr-defined]

        scroll.setDocumentView_(tv)
        cv.addSubview_(scroll)
        self._scroll_view = scroll
        self._text_view = tv

        # Placeholder label (shown when text area is empty)
        ph = NSTextField.alloc().initWithFrame_(
            NSMakeRect(16, _ACTION_BAR_H + _TEXT_AREA_H - 34, _W - 32, 22))
        ph.setEditable_(False)
        ph.setBezeled_(False)
        ph.setDrawsBackground_(False)
        ph.setStringValue_("Paste or type text to translate…")
        ph.setTextColor_(NSColor.placeholderTextColor())
        ph.setFont_(NSFont.systemFontOfSize_(14.0))
        ph.setAutoresizingMask_(_STICK_TOP)
        ph.setEnabled_(False)
        cv.addSubview_(ph)
        self._placeholder_label = ph

    # ── Progress overlay ──────────────────────────────────────────────────────

    def _build_progress_overlay(self, cv: NSView) -> None:
        from AppKit import NSBox
        overlay_y = _ACTION_BAR_H + 6
        overlay_w = _W - 16

        box = NSBox.alloc().initWithFrame_(
            NSMakeRect(8, overlay_y, overlay_w, _PROGRESS_H))
        box.setBoxType_(4)         # NSBoxCustom
        box.setTitlePosition_(0)   # NSNoTitle
        box.setFillColor_(NSColor.controlBackgroundColor())
        box.setCornerRadius_(8.0)
        box.setBorderWidth_(0.5)
        box.setContentViewMargins_(NSMakeSize(0.0, 0.0))
        box.setHidden_(True)
        box.setAutoresizingMask_(_STICK_BOTTOM)
        cv.addSubview_(box)
        self._progress_overlay = box

        # Use known dimensions to avoid reading bounds before layout
        # Box frame: (8, overlay_y, overlay_w, _PROGRESS_H=36)
        inner = box.contentView()
        spinner_y = (_PROGRESS_H - 16) // 2   # centre a 16-px spinner
        label_y = (_PROGRESS_H - 16) // 2     # centre a 16-px label
        btn_y = (_PROGRESS_H - 24) // 2       # centre a 24-px button

        # Spinner
        spinner = NSProgressIndicator.alloc().initWithFrame_(
            NSMakeRect(8, spinner_y, 16, 16))
        spinner.setStyle_(1)    # NSProgressIndicatorSpinningStyle
        spinner.setControlSize_(1)  # NSControlSizeSmall
        spinner.setIndeterminate_(True)
        spinner.setDisplayedWhenStopped_(False)
        inner.addSubview_(spinner)
        self._spinner = spinner

        # "Translating…" label
        status_lbl = NSTextField.alloc().initWithFrame_(
            NSMakeRect(30, label_y, 180, 16))
        status_lbl.setEditable_(False)
        status_lbl.setBezeled_(False)
        status_lbl.setDrawsBackground_(False)
        status_lbl.setStringValue_("Translating…")
        status_lbl.setFont_(NSFont.systemFontOfSize_(12.0))
        inner.addSubview_(status_lbl)

        # Cancel button (right-anchored within the known overlay width)
        cancel_btn = _make_button(
            "Cancel",
            NSMakeRect(overlay_w - 80, btn_y, 68, 24),
            inner, self, "onCancel:")
        cancel_btn.setAutoresizingMask_(_STICK_RIGHT)
        self._cancel_btn = cancel_btn

    # ── Action bar ────────────────────────────────────────────────────────────

    def _build_action_bar(self, cv: NSView) -> None:
        bar = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, _W, _ACTION_BAR_H))
        bar.setAutoresizingMask_(_STICK_BOTTOM)
        cv.addSubview_(bar)

        _make_separator(_W, _ACTION_BAR_H - 1, cv)

        BH = 28
        BY = (_ACTION_BAR_H - BH) // 2  # vertically centred

        _make_button("Copy", NSMakeRect(10, BY, 60, BH), bar, self, "onCopy:")

        self._show_original_btn = _make_button(
            "Show Original", NSMakeRect(78, BY, 120, BH), bar, self,
            "onShowOriginal:")
        self._show_original_btn.setHidden_(True)

        _make_button("Clear", NSMakeRect(206, BY, 60, BH), bar, self, "onClear:")

    # ── Shortcut application ──────────────────────────────────────────────────

    def _apply_shortcut(self, shortcut_str: str) -> None:
        key, mask = parse_shortcut(shortcut_str)
        if key:
            self._translate_btn.setKeyEquivalent_(key)
            self._translate_btn.setKeyEquivalentModifierMask_(mask)

    # ── Translator lifecycle ──────────────────────────────────────────────────

    def _get_or_create_translator(self) -> Translator:
        model_path = self._model_manager.get_model_path(self._config.selected_model)
        if model_path is None:
            raise RuntimeError(f"Model not found: {self._config.selected_model}")
        if (self._translator is None or
                self._current_model != self._config.selected_model):
            if self._translator:
                self._translator.unload()
            self._translator = Translator(model_path)
            self._current_model = self._config.selected_model
        return self._translator

    # ── Actions ───────────────────────────────────────────────────────────────

    def onTranslate_(self, sender) -> None:
        text = str(self._text_view.string())
        if not text.strip():
            return

        self._original_text = text
        self._cancelled = False

        # Hide original button until this translation completes
        self._show_original_btn.setHidden_(True)

        # Clear text and lock UI
        self._text_view.setString_("")
        self._text_view.setEditable_(False)
        self._translate_btn.setEnabled_(False)
        self._placeholder_label.setHidden_(True)
        self._progress_overlay.setHidden_(False)
        self._spinner.startAnimation_(None)

        try:
            translator = self._get_or_create_translator()
        except RuntimeError as exc:
            self._show_error(str(exc))
            self._restore_after_cancel(text)
            return

        def on_token(t: str) -> None:
            if self._cancelled:
                return
            def append():
                ts = self._text_view.textStorage()
                ts.beginEditing()
                ts.mutableString().appendString_(t)
                ts.endEditing()
                # Scroll to end
                length = self._text_view.string().length()
                self._text_view.scrollRangeToVisible_(NSMakeRange(length, 0))
            NSOperationQueue.mainQueue().addOperationWithBlock_(append)

        def run() -> None:
            try:
                translator.translate(
                    text,
                    self._config.source_lang,
                    self._config.target_lang,
                    self._config.translation_mode,
                    tone=self._config.selected_tone,
                    custom_tone=self._config.custom_tone,
                    on_token=on_token,
                )
            except Exception as exc:
                def show_err():
                    if not self._cancelled:
                        self._show_error(str(exc))
                        self._restore_after_cancel(text)
                NSOperationQueue.mainQueue().addOperationWithBlock_(show_err)
                return

            def done():
                self._spinner.stopAnimation_(None)
                self._progress_overlay.setHidden_(True)
                self._text_view.setEditable_(True)
                self._translate_btn.setEnabled_(True)
                if not self._cancelled:
                    self._show_original_btn.setHidden_(False)
            NSOperationQueue.mainQueue().addOperationWithBlock_(done)

        threading.Thread(target=run, daemon=True).start()

    # Called from right-click context menu (target-action)
    def translateAction_(self, sender) -> None:
        self.onTranslate_(sender)

    def onCancel_(self, sender) -> None:
        self._cancelled = True
        text = self._original_text or ""
        self._restore_after_cancel(text)

    def _restore_after_cancel(self, original_text: str) -> None:
        self._spinner.stopAnimation_(None)
        self._progress_overlay.setHidden_(True)
        self._text_view.setEditable_(True)
        self._translate_btn.setEnabled_(True)
        self._text_view.setString_(original_text)
        self._show_original_btn.setHidden_(True)
        self._placeholder_label.setHidden_(bool(original_text))

    def onShowOriginal_(self, sender) -> None:
        if self._original_text:
            self._text_view.setString_(self._original_text)
        self._show_original_btn.setHidden_(True)

    def onCopy_(self, sender) -> None:
        text = str(self._text_view.string())
        if text:
            pb = NSPasteboard.generalPasteboard()
            pb.clearContents()
            pb.setString_forType_(text, NSPasteboardTypeString)

    def onClear_(self, sender) -> None:
        self._text_view.setString_("")
        self._original_text = None
        self._show_original_btn.setHidden_(True)
        self._placeholder_label.setHidden_(False)

    def onSwap_(self, sender) -> None:
        src = self._config.source_lang
        tgt = self._config.target_lang
        self._config.source_lang = tgt
        self._config.target_lang = src
        _select_popup(self._src_popup, LANGUAGES, self._config.source_lang)
        _select_popup(self._tgt_popup, LANGUAGES, self._config.target_lang)
        save_config(self._config)

    def onSourceLangChanged_(self, sender) -> None:
        idx = sender.indexOfSelectedItem()
        if 0 <= idx < len(LANGUAGES):
            self._config.source_lang = LANGUAGES[idx]
            save_config(self._config)

    def onTargetLangChanged_(self, sender) -> None:
        idx = sender.indexOfSelectedItem()
        if 0 <= idx < len(LANGUAGES):
            self._config.target_lang = LANGUAGES[idx]
            save_config(self._config)

    def onModeChanged_(self, sender) -> None:
        is_enhanced = sender.selectedSegment() == 1
        self._config.translation_mode = "enhanced" if is_enhanced else "literal"
        self._tone_btn.setHidden_(not is_enhanced)
        save_config(self._config)

    def onToneClicked_(self, sender) -> None:
        def on_apply(tone: str, custom: str) -> None:
            self._tone_btn.setTitle_(f"Tone: {tone}")
            save_config(self._config)

        self._tone_picker.show(
            sender.bounds(), sender, self._config, on_apply=on_apply)

    def onSettingsClicked_(self, sender) -> None:
        def on_save(config: AppConfig) -> None:
            self._apply_shortcut(config.translate_shortcut)

        self._settings_panel.show(
            sender, self._config, on_save=on_save)

    def _on_model_changed(self, model_name: str) -> None:
        save_config(self._config)
        # Translator will be recreated on next translation (lazy)

    # ── NSTextViewDelegate ────────────────────────────────────────────────────

    def textDidChange_(self, notification) -> None:
        has_text = bool(str(self._text_view.string()).strip())
        self._placeholder_label.setHidden_(has_text)

    # ── Error display ─────────────────────────────────────────────────────────

    def _show_error(self, message: str) -> None:
        from AppKit import NSAlert
        alert = NSAlert.alloc().init()
        alert.setMessageText_("Translation error")
        alert.setInformativeText_(message)
        alert.runModal()


# ── Layout helpers ────────────────────────────────────────────────────────────

def _make_button(title: str, frame, parent: NSView,
                 target, action: str) -> NSButton:
    btn = NSButton.alloc().initWithFrame_(frame)
    btn.setTitle_(title)
    btn.setBezelStyle_(NSBezelStyleRounded)
    btn.setTarget_(target)
    btn.setAction_(action)
    parent.addSubview_(btn)
    return btn


def _make_popup(items: list[str], frame, parent: NSView) -> NSPopUpButton:
    popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(frame, False)
    if items:
        popup.addItemsWithTitles_(items)
    parent.addSubview_(popup)
    return popup


def _select_popup(popup: NSPopUpButton, items: list[str], value: str) -> None:
    try:
        idx = items.index(value)
    except ValueError:
        idx = 0
    popup.selectItemAtIndex_(idx)


def _make_separator(width: float, y: float, parent: NSView) -> None:
    from AppKit import NSBox
    sep = NSBox.alloc().initWithFrame_(NSMakeRect(0, y, width, 1))
    sep.setBoxType_(2)  # NSBoxSeparator
    sep.setAutoresizingMask_(NSViewWidthSizable)
    parent.addSubview_(sep)
