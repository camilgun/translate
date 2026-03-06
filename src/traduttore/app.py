"""
App bootstrap: menu bar app lifecycle + translation orchestration.
"""

from __future__ import annotations

import objc
import threading
from AppKit import (
    NSApplication, NSObject, NSAlert, NSOperationQueue,
    NSApplicationActivationPolicyAccessory,
)

from traduttore.config import load as load_config, save as save_config
from traduttore.core.model_manager import ModelManager, SUPPORTED_MODELS
from traduttore.core.translator import Translator
from traduttore.core.text_handler import (
    get_selected_text, paste_text, is_focused_element_editable,
)
from traduttore.core.language_detector import detect_language
from traduttore.core.hotkey import GlobalHotkeyManager
from traduttore.ui.menu_bar import MenuBarController
from traduttore.ui.loading_panel import LoadingPanel
from traduttore.ui.translation_popup import TranslationPopup


class AppDelegate(NSObject):

    # ── Setup (called by main()) ───────────────────────────────────────────────

    @objc.python_method
    def setup(self, config, model_manager) -> None:
        self._config = config
        self._model_manager = model_manager
        self._translator: Translator | None = None
        self._current_model_name: str | None = None
        self._translating = False
        self._cancelled = False

    # ── AppKit lifecycle ──────────────────────────────────────────────────────

    def applicationDidFinishLaunching_(self, notification) -> None:
        # 1. Check Accessibility permissions (needed for global hotkey + paste)
        self._check_accessibility_permissions()

        # 2. Scan for models
        models = self._model_manager.scan()
        if not models:
            self._show_onboarding()
            return

        # 3. Set up all components
        self._setup_components(models)

    def applicationShouldTerminateAfterLastWindowClosed_(self, sender) -> bool:
        # Menu bar app: don't quit when windows close
        return False

    # ── Component setup ───────────────────────────────────────────────────────

    @objc.python_method
    def _setup_components(self, models) -> None:
        # Floating panels
        self._loading_panel = LoadingPanel.alloc().init()
        self._loading_panel.setup(on_cancel=self._cancel_translation)

        self._translation_popup = TranslationPopup.alloc().init()

        # Global hotkey
        self._hotkey = GlobalHotkeyManager(on_triggered=self._on_hotkey)
        self._hotkey.start(self._config.translate_shortcut)

        # Menu bar (last, so it appears after all other setup)
        self._menu_bar = MenuBarController.alloc().init()
        self._menu_bar.setup(
            config=self._config,
            model_manager=self._model_manager,
            models=models,
            hotkey_manager=self._hotkey,
            on_config_changed=self._on_config_changed,
        )

    # ── Hotkey → Translation flow ─────────────────────────────────────────────

    @objc.python_method
    def _on_hotkey(self) -> None:
        """Fired by GlobalHotkeyManager (may be on any thread)."""
        NSOperationQueue.mainQueue().addOperationWithBlock_(
            self._check_and_start_translation)

    @objc.python_method
    def _check_and_start_translation(self) -> None:
        """Called on main thread."""
        if self._translating:
            return
        self._translating = True
        self._cancelled = False
        threading.Thread(
            target=self._translation_flow, daemon=True).start()

    @objc.python_method
    def _translation_flow(self) -> None:
        """Background thread: capture → translate → paste/popup."""
        # Step 1: capture selected text (blocks up to 0.5 s)
        selected, old_clipboard = get_selected_text()
        if not selected or not selected.strip() or self._cancelled:
            if not self._cancelled:
                NSOperationQueue.mainQueue().addOperationWithBlock_(
                    lambda: self._show_capture_failure_feedback())
            NSOperationQueue.mainQueue().addOperationWithBlock_(
                self._cleanup_after_translation)
            return

        # Step 2: show loading indicator
        NSOperationQueue.mainQueue().addOperationWithBlock_(
            self._loading_panel.show)

        # Step 3: resolve translation direction
        src, tgt = self._resolve_direction(selected)
        if src is None:
            # Language not in the configured pair → ignore
            NSOperationQueue.mainQueue().addOperationWithBlock_(
                self._cleanup_after_translation)
            return

        # Step 4: ensure translator is ready
        if not self._ensure_translator():
            NSOperationQueue.mainQueue().addOperationWithBlock_(
                self._cleanup_after_translation)
            return

        # Step 5: translate
        result: str | None = None
        try:
            result = self._translator.translate(
                selected,
                src,
                tgt,
                self._config.translation_mode,
                self._config.selected_tone,
                self._config.custom_tone,
                on_token=None,
            )
        except Exception:
            result = None

        if self._cancelled:
            NSOperationQueue.mainQueue().addOperationWithBlock_(
                self._cleanup_after_translation)
            return

        # Step 6: apply result
        if result and result.strip():
            if is_focused_element_editable():
                paste_text(result, old_clipboard)
            else:
                translation = result  # capture for closure
                NSOperationQueue.mainQueue().addOperationWithBlock_(
                    lambda: self._translation_popup.show(translation))

        NSOperationQueue.mainQueue().addOperationWithBlock_(
            self._cleanup_after_translation)

    @objc.python_method
    def _cleanup_after_translation(self) -> None:
        """Called on main thread after translation completes or fails."""
        self._loading_panel.hide()
        self._translating = False
        self._cancelled = False

    @objc.python_method
    def _show_capture_failure_feedback(self) -> None:
        self._translation_popup.show(
            "Non sono riuscito a leggere il testo selezionato in questa app.\n\n"
            "Prova a riselezionare il testo e verifica che Traduttore abbia "
            "i permessi Accessibilità in Impostazioni di Sistema.")

    @objc.python_method
    def _cancel_translation(self) -> None:
        self._cancelled = True

    # ── Direction resolution ──────────────────────────────────────────────────

    @objc.python_method
    def _resolve_direction(self, text: str) -> tuple[str | None, str | None]:
        """
        Returns (source_lang, target_lang) or (None, None) if translation
        should be skipped (language not in the configured pair).
        """
        src = self._config.source_lang
        tgt = self._config.target_lang

        if not self._config.auto_detect_lang:
            return src, tgt

        detected = detect_language(text)
        if detected == src:
            return src, tgt
        elif detected == tgt:
            return tgt, src
        else:
            # Language not in the configured pair → skip silently
            return None, None

    # ── Translator management ─────────────────────────────────────────────────

    @objc.python_method
    def _ensure_translator(self) -> bool:
        """Create or reuse a Translator for the currently selected model."""
        model_path = self._model_manager.get_model_path(
            self._config.selected_model)
        if model_path is None:
            return False

        if self._current_model_name != self._config.selected_model:
            if self._translator is not None:
                self._translator.unload()
            self._translator = Translator(model_path)
            self._current_model_name = self._config.selected_model

        return True

    # ── Config change callback ────────────────────────────────────────────────

    @objc.python_method
    def _on_config_changed(self, config) -> None:
        """Called by MenuBarController whenever a setting is changed."""
        self._config = config
        # If the model changed, the translator will be re-created on next use
        if self._current_model_name != config.selected_model:
            if self._translator is not None:
                self._translator.unload()
            self._translator = None
            self._current_model_name = None

    # ── Accessibility permissions ─────────────────────────────────────────────

    @objc.python_method
    def _check_accessibility_permissions(self) -> None:
        try:
            import ApplicationServices as AS
            if AS.AXIsProcessTrusted():
                return
            # Prompt the system dialog
            AS.AXIsProcessTrustedWithOptions_(
                {"AXTrustedCheckOptionPrompt": True})
        except Exception:
            pass

    # ── No-models onboarding ──────────────────────────────────────────────────

    @objc.python_method
    def _show_onboarding(self) -> None:
        alert = NSAlert.alloc().init()
        alert.setMessageText_("Nessun modello trovato")
        alert.setInformativeText_(
            "Traduttore ha bisogno di un modello Qwen MLX per funzionare.\n"
            "Il modello consigliato (Qwen3.5-9B, ~5.6 GB) verrà scaricato "
            "da HuggingFace.")
        alert.addButtonWithTitle_("Scarica modello 9B")
        alert.addButtonWithTitle_("Esci")

        response = alert.runModal()
        if response == 1001:  # "Esci"
            NSApplication.sharedApplication().terminate_(None)
            return

        self._download_default_model()

    @objc.python_method
    def _download_default_model(self) -> None:
        hf_repo = next(
            (m["hf_repo"] for m in SUPPORTED_MODELS if "9B" in m["name"]),
            "mlx-community/Qwen3.5-9B-MLX-4bit")

        def download():
            try:
                self._model_manager.download(hf_repo)
            except Exception as exc:
                def show_err():
                    err = NSAlert.alloc().init()
                    err.setMessageText_("Download fallito")
                    err.setInformativeText_(str(exc))
                    err.runModal()
                NSOperationQueue.mainQueue().addOperationWithBlock_(show_err)
                return

            models = self._model_manager.scan()

            def on_done():
                self._setup_components(models)

            NSOperationQueue.mainQueue().addOperationWithBlock_(on_done)

        threading.Thread(target=download, daemon=True).start()


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> int:
    config = load_config()
    model_manager = ModelManager(config)

    app = NSApplication.sharedApplication()
    # Hide from Dock and Cmd+Tab switcher — pure menu bar app
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)

    delegate = AppDelegate.alloc().init()
    delegate.setup(config, model_manager)
    app.setDelegate_(delegate)

    app.run()
    return 0
