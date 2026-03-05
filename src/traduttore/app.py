"""
App bootstrap: NSApplication lifecycle + AppDelegate.
"""

from __future__ import annotations

import objc
from AppKit import (
    NSApplication, NSObject, NSAlert,
    NSApplicationActivationPolicyRegular,
)

from traduttore.config import load as load_config, save as save_config
from traduttore.core.model_manager import ModelManager, SUPPORTED_MODELS
from traduttore.ui.main_window import MainWindow


class AppDelegate(NSObject):

    def applicationDidFinishLaunching_(self, notification) -> None:
        config = self._config
        model_manager = self._model_manager
        models = model_manager.scan()

        if not models:
            self._show_onboarding(model_manager, config)
            return

        self._open_main_window(config, model_manager)

    def applicationShouldTerminateAfterLastWindowClosed_(self, sender) -> bool:
        return True

    # ── Window creation ───────────────────────────────────────────────────────

    @objc.python_method
    def _open_main_window(self, config, model_manager) -> None:
        self._main_window = MainWindow.alloc().initWithConfig_modelManager_(
            config, model_manager)
        self._main_window.show()

    # ── No-models onboarding ──────────────────────────────────────────────────

    @objc.python_method
    def _show_onboarding(self, model_manager, config) -> None:
        alert = NSAlert.alloc().init()
        alert.setMessageText_("No models found")
        alert.setInformativeText_(
            "Traduttore needs a Qwen MLX model to work.\n"
            "The recommended model (Qwen3.5-9B, ~5.6 GB) will be "
            "downloaded from HuggingFace.")
        alert.addButtonWithTitle_("Download 9B model")
        alert.addButtonWithTitle_("Quit")

        response = alert.runModal()

        if response == 1001:   # "Quit" button (second button = 1001)
            NSApplication.sharedApplication().terminate_(None)
            return

        # "Download 9B model" clicked
        self._download_default_model(model_manager, config)

    @objc.python_method
    def _download_default_model(self, model_manager, config) -> None:
        import threading
        from AppKit import NSProgressIndicator, NSAlert

        # Show progress alert
        progress_alert = NSAlert.alloc().init()
        progress_alert.setMessageText_("Downloading model…")
        progress_alert.setInformativeText_(
            "Downloading Qwen3.5-9B (~5.6 GB). This may take a while.")
        progress_alert.layout()

        # Run download in background, then reload
        hf_repo = next(
            (m["hf_repo"] for m in SUPPORTED_MODELS if "9B" in m["name"]),
            "mlx-community/Qwen3.5-9B-MLX-4bit")

        def download():
            try:
                model_manager.download(hf_repo)
            except Exception as exc:
                def show_err():
                    err = NSAlert.alloc().init()
                    err.setMessageText_("Download failed")
                    err.setInformativeText_(str(exc))
                    err.runModal()
                from AppKit import NSOperationQueue
                NSOperationQueue.mainQueue().addOperationWithBlock_(show_err)
                return

            def open_window():
                self._open_main_window(config, model_manager)
            from AppKit import NSOperationQueue
            NSOperationQueue.mainQueue().addOperationWithBlock_(open_window)

        threading.Thread(target=download, daemon=True).start()


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> int:
    config = load_config()
    model_manager = ModelManager(config)

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyRegular)

    delegate = AppDelegate.alloc().init()
    delegate._config = config
    delegate._model_manager = model_manager
    app.setDelegate_(delegate)

    app.activateIgnoringOtherApps_(True)
    app.run()
    return 0
