"""
LoadingPanel — small floating "Traduzione in corso..." indicator.

Non-focus-stealing NSPanel that floats above all other windows.
"""

from __future__ import annotations

import objc
from AppKit import (
    NSObject, NSPanel, NSView, NSTextField, NSButton, NSProgressIndicator,
    NSFont, NSColor, NSMakeRect, NSBackingStoreBuffered,
    NSWindowStyleMaskBorderless, NSFloatingWindowLevel,
    NSBezelStyleRounded, NSProgressIndicatorStyleSpinning, NSScreen,
    NSControlSizeSmall,
)


_W = 300
_H = 52


class LoadingPanel(NSObject):
    """
    Usage:
        panel = LoadingPanel.alloc().init()
        panel.setup_(on_cancel=callback)
        panel.show()
        panel.hide()
    """

    @objc.python_method
    def setup(self, on_cancel=None) -> None:
        self._on_cancel = on_cancel
        self._panel = self._build_panel()

    @objc.python_method
    def show(self) -> None:
        self._panel.orderFront_(None)

    @objc.python_method
    def hide(self) -> None:
        self._panel.orderOut_(None)

    # ── Build ─────────────────────────────────────────────────────────────────

    @objc.python_method
    def _build_panel(self) -> NSPanel:
        screen = NSScreen.mainScreen()
        screen_rect = screen.frame() if screen else NSMakeRect(0, 0, 1440, 900)
        x = (screen_rect.size.width - _W) / 2
        y = screen_rect.size.height - 130  # near top of screen

        panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, y, _W, _H),
            NSWindowStyleMaskBorderless,
            NSBackingStoreBuffered,
            False,
        )
        panel.setLevel_(NSFloatingWindowLevel)
        panel.setHidesOnDeactivate_(False)
        panel.setBecomesKeyOnlyIfNeeded_(True)
        panel.setHasShadow_(True)
        panel.setOpaque_(True)
        panel.setBackgroundColor_(NSColor.windowBackgroundColor())

        content = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, _W, _H))
        content.setWantsLayer_(True)
        content.layer().setCornerRadius_(10.0)
        content.layer().setMasksToBounds_(True)

        # Spinner
        spinner = NSProgressIndicator.alloc().initWithFrame_(
            NSMakeRect(12, (_H - 18) / 2, 18, 18))
        spinner.setStyle_(NSProgressIndicatorStyleSpinning)
        spinner.setControlSize_(NSControlSizeSmall)
        spinner.startAnimation_(None)
        content.addSubview_(spinner)

        # Label
        label = NSTextField.alloc().initWithFrame_(
            NSMakeRect(38, (_H - 18) / 2, 170, 18))
        label.setEditable_(False)
        label.setBezeled_(False)
        label.setDrawsBackground_(False)
        label.setStringValue_("Traduzione in corso…")
        label.setFont_(NSFont.systemFontOfSize_(12.0))
        content.addSubview_(label)

        # Cancel button
        cancel = NSButton.alloc().initWithFrame_(NSMakeRect(215, 11, 74, 28))
        cancel.setTitle_("Annulla")
        cancel.setBezelStyle_(NSBezelStyleRounded)
        cancel.setTarget_(self)
        cancel.setAction_("onCancel:")
        content.addSubview_(cancel)

        panel.setContentView_(content)
        return panel

    def onCancel_(self, sender) -> None:
        if self._on_cancel:
            self._on_cancel()
        self.hide()
