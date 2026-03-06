"""
User configuration persisted via NSUserDefaults.

Session 2: migrated from JSON-file backend. Callers use only load()/save().
The AppConfig dataclass interface is unchanged from Session 1.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


def _default_search_paths() -> list[str]:
    return [
        str(Path.home() / ".lmstudio" / "models"),
        str(Path.home() / ".cache" / "huggingface" / "hub"),
        str(Path(__file__).parent.parent.parent / "models"),  # project-local
    ]


@dataclass
class AppConfig:
    selected_model: str = "Qwen3.5-9B-MLX-4bit"
    source_lang: str = "Italian"
    target_lang: str = "English"
    translation_mode: str = "literal"          # "literal" | "enhanced"
    selected_tone: str = "Formal"
    custom_tone: str = ""
    auto_translate_on_paste: bool = False
    auto_detect_lang: bool = False
    model_search_paths: list[str] = field(default_factory=_default_search_paths)
    translate_shortcut: str = "cmd+return"


def load() -> AppConfig:
    """Load config from NSUserDefaults, returning defaults for unset keys."""
    from Foundation import NSUserDefaults
    d = NSUserDefaults.standardUserDefaults()

    paths = d.stringArrayForKey_("modelSearchPaths")

    return AppConfig(
        selected_model=d.stringForKey_("selectedModel") or "Qwen3.5-9B-MLX-4bit",
        source_lang=d.stringForKey_("sourceLang") or "Italian",
        target_lang=d.stringForKey_("targetLang") or "English",
        translation_mode=d.stringForKey_("translationMode") or "literal",
        selected_tone=d.stringForKey_("selectedTone") or "Formal",
        custom_tone=d.stringForKey_("customTone") or "",
        auto_translate_on_paste=bool(d.boolForKey_("autoTranslateOnPaste")),
        auto_detect_lang=bool(d.boolForKey_("autoDetectLang")),
        model_search_paths=list(paths) if paths else _default_search_paths(),
        translate_shortcut=d.stringForKey_("translateShortcut") or "cmd+return",
    )


def save(config: AppConfig) -> None:
    """Persist config to NSUserDefaults."""
    from Foundation import NSUserDefaults
    d = NSUserDefaults.standardUserDefaults()

    d.setObject_forKey_(config.selected_model, "selectedModel")
    d.setObject_forKey_(config.source_lang, "sourceLang")
    d.setObject_forKey_(config.target_lang, "targetLang")
    d.setObject_forKey_(config.translation_mode, "translationMode")
    d.setObject_forKey_(config.selected_tone, "selectedTone")
    d.setObject_forKey_(config.custom_tone, "customTone")
    d.setBool_forKey_(config.auto_translate_on_paste, "autoTranslateOnPaste")
    d.setBool_forKey_(config.auto_detect_lang, "autoDetectLang")
    d.setObject_forKey_(config.model_search_paths, "modelSearchPaths")
    d.setObject_forKey_(config.translate_shortcut, "translateShortcut")
    d.synchronize()
