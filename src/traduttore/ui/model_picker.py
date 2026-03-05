"""
ModelPicker — populates and manages the model NSPopUpButton in the toolbar.
"""

from __future__ import annotations

import objc
from AppKit import NSObject

from traduttore.config import AppConfig
from traduttore.core.model_manager import ModelInfo


def display_name(model_name: str) -> str:
    """Convert internal model name to a short human-readable label."""
    if "35B" in model_name:
        return "Qwen3.5-35B (MoE)"
    if "9B" in model_name:
        return "Qwen3.5-9B"
    if "0.8B" in model_name:
        return "Qwen3.5-0.8B"
    return model_name


class ModelPicker(NSObject):
    """
    Manages an NSPopUpButton that lets the user choose the active model.

    Usage:
        picker = ModelPicker.alloc().init()
        picker.setupButton_models_config_onChanged_(
            button, models, config, callback)
    """

    @objc.python_method
    def setup(self, button, models: list[ModelInfo], config: AppConfig,
              on_changed=None) -> None:
        """
        Populate button with detected models; pre-select the configured one.

        on_changed(model_name: str) is called when the selection changes.
        """
        self._button = button
        self._models = models
        self._config = config
        self._on_changed = on_changed

        button.removeAllItems()

        if not models:
            button.addItemWithTitle_("No models found")
            button.setEnabled_(False)
            return

        for m in models:
            button.addItemWithTitle_(display_name(m.name))

        # Select the configured model, fall back to default, then first
        target_name = config.selected_model
        idx = self._index_for_name(target_name)
        if idx == -1:
            idx = next(
                (i for i, m in enumerate(models) if m.is_default), 0)
        button.selectItemAtIndex_(idx)
        if 0 <= idx < len(models):
            config.selected_model = models[idx].name

        button.setTarget_(self)
        button.setAction_("onSelectionChanged:")

    @objc.python_method
    def _index_for_name(self, name: str) -> int:
        for i, m in enumerate(self._models):
            if m.name == name:
                return i
        return -1

    def onSelectionChanged_(self, sender) -> None:
        idx = sender.indexOfSelectedItem()
        if 0 <= idx < len(self._models):
            self._config.selected_model = self._models[idx].name
            if self._on_changed:
                self._on_changed(self._models[idx].name)
