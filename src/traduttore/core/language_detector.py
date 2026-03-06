"""
Language detection using langdetect.
Maps ISO 639-1 codes to language names used in AppConfig.
"""

from __future__ import annotations

_CODE_TO_NAME: dict[str, str] = {
    "it": "Italian",
    "en": "English",
    "fr": "French",
    "de": "German",
    "es": "Spanish",
    "pt": "Portuguese",
    "ja": "Japanese",
    "zh-cn": "Chinese (Simplified)",
    "zh-tw": "Chinese (Traditional)",
    "ko": "Korean",
    "ar": "Arabic",
    "ru": "Russian",
    "nl": "Dutch",
    "pl": "Polish",
    "tr": "Turkish",
}


def detect_language(text: str) -> str | None:
    """
    Detect the language of text.

    Returns a language name (e.g. 'Italian') matching the values in AppConfig,
    or None if the text is too short or detection is uncertain.
    """
    if len(text.strip()) < 10:
        return None
    try:
        from langdetect import detect, DetectorFactory, LangDetectException
        DetectorFactory.seed = 0  # reproducible results
        code = detect(text)
        return _CODE_TO_NAME.get(code)
    except Exception:
        return None
