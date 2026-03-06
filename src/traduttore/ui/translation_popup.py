"""
TranslationPopup — floating panel showing a translation result.

The user can read the result, copy it manually, or dismiss the popup.
"""

from __future__ import annotations

import objc
from AppKit import (
    NSObject, NSPanel, NSScrollView, NSTextView, NSButton, NSTextField,
    NSFont, NSColor, NSMakeRect, NSBackingStoreBuffered,
    NSWindowStyleMaskTitled, NSWindowStyleMaskClosable,
    NSFloatingWindowLevel, NSBezelStyleRounded, NSScreen, NSEvent,
    NSViewWidthSizable, NSViewHeightSizable,
)
from Foundation import NSMakeRange


_W = 380
_H = 220
_MARGIN = 12


class TranslationPopup(NSObject):
    """
    Usage:
        popup = TranslationPopup.alloc().init()
        popup.show("translated text here")
        popup.hide()
    """

    @objc.python_method
    def show(self, text: str) -> None:
        if not hasattr(self, "_panel") or self._panel is None:
            self._panel = self._build_panel()
        self._text_view.setString_(text)
        self._text_view.setSelectedRange_(NSMakeRange(0, 0))

        # Position near mouse cursor
        mouse = NSEvent.mouseLocation()
        screen = NSScreen.mainScreen()
        sr = screen.visibleFrame() if screen else NSMakeRect(0, 0, 1440, 900)
        x = min(mouse.x + 12, sr.origin.x + sr.size.width - _W)
        y = max(mouse.y - _H - 12, sr.origin.y)
        self._panel.setFrameOrigin_((x, y))
        self._panel.orderFront_(None)

    @objc.python_method
    def hide(self) -> None:
        if hasattr(self, "_panel") and self._panel:
            self._panel.orderOut_(None)

    # ── Build ─────────────────────────────────────────────────────────────────

    @objc.python_method
    def _build_panel(self) -> NSPanel:
        panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, _W, _H),
            NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered,
            False,
        )
        panel.setTitle_("Traduzione")
        panel.setLevel_(NSFloatingWindowLevel)
        panel.setHidesOnDeactivate_(False)
        panel.setBecomesKeyOnlyIfNeeded_(True)

        cv = panel.contentView()

        # Scrollable text area
        scroll = NSScrollView.alloc().initWithFrame_(
            NSMakeRect(_MARGIN, 44, _W - 2 * _MARGIN, _H - 80))
        scroll.setHasVerticalScroller_(True)
        scroll.setAutoresizingMask_(NSViewWidthSizable | NSViewHeightSizable)

        text_view = NSTextView.alloc().initWithFrame_(
            NSMakeRect(0, 0, _W - 2 * _MARGIN, _H - 80))
        text_view.setEditable_(False)
        text_view.setSelectable_(True)
        text_view.setFont_(NSFont.systemFontOfSize_(13.0))
        text_view.setAutoresizingMask_(NSViewWidthSizable | NSViewHeightSizable)
        scroll.setDocumentView_(text_view)
        self._text_view = text_view
        cv.addSubview_(scroll)

        # Action buttons
        copy_btn = NSButton.alloc().initWithFrame_(
            NSMakeRect(_W - _MARGIN - 168, 10, 80, 28))
        copy_btn.setTitle_("Copia")
        copy_btn.setBezelStyle_(NSBezelStyleRounded)
        copy_btn.setKeyEquivalent_("\r")
        copy_btn.setTarget_(self)
        copy_btn.setAction_("onCopy:")
        cv.addSubview_(copy_btn)

        close_btn = NSButton.alloc().initWithFrame_(
            NSMakeRect(_W - _MARGIN - 80, 10, 80, 28))
        close_btn.setTitle_("Chiudi")
        close_btn.setBezelStyle_(NSBezelStyleRounded)
        close_btn.setTarget_(self)
        close_btn.setAction_("onClose:")
        cv.addSubview_(close_btn)

        return panel

    def onCopy_(self, sender) -> None:
        from AppKit import NSPasteboard, NSPasteboardTypeString
        text = str(self._text_view.string())
        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        pb.setString_forType_(text, NSPasteboardTypeString)
        self.hide()

    def onClose_(self, sender) -> None:
        self.hide()
