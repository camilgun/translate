"""
Translation engine: prompt construction + MLX inference.

stream_generate() is synchronous and blocks the calling thread.
In Session 2, the UI calls translate() from a background thread.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable


class Translator:
    def __init__(self, model_path: str | Path) -> None:
        self._model_path = Path(model_path)
        self._model = None
        self._tokenizer = None

    def _ensure_loaded(self) -> None:
        """
        Lazy-load the model on first use. Keeps it in memory for subsequent calls.

        Uses strict=False to handle VL (Vision-Language) models — like Qwen3.5 —
        which include a vision tower in their weights but are used here for
        text-only inference. The vision tower parameters are simply ignored.
        """
        if self._model is not None:
            return
        from mlx_lm.utils import load_model, load_tokenizer
        self._model, _ = load_model(self._model_path, strict=False)
        self._tokenizer = load_tokenizer(self._model_path)

    def translate(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
        mode: str,
        tone: str = "",
        custom_tone: str = "",
        on_token: Callable[[str], None] | None = None,
    ) -> str:
        """
        Translate text using the loaded MLX model.

        Args:
            text:        Source text to translate.
            source_lang: Language name, e.g. "Italian".
            target_lang: Language name, e.g. "English".
            mode:        "literal" or "enhanced".
            tone:        Tone preset name (used when mode="enhanced").
            custom_tone: Free-text tone instruction; overrides tone if non-empty.
            on_token:    Called with each generated token string as it streams.

        Returns:
            The full translated text as a single string.
        """
        self._ensure_loaded()
        messages = self._build_messages(text, source_lang, target_lang, mode, tone, custom_tone)

        # enable_thinking=False suppresses Qwen3.x chain-of-thought output.
        # Falls back gracefully on tokenizers that don't support this parameter.
        try:
            prompt = self._tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
        except TypeError:
            prompt = self._tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )

        from mlx_lm import stream_generate

        result_tokens: list[str] = []
        for response in stream_generate(self._model, self._tokenizer, prompt, max_tokens=2048):
            token = response.text
            result_tokens.append(token)
            if on_token:
                on_token(token)

        return "".join(result_tokens)

    def unload(self) -> None:
        """Release model from memory. Call before switching to a different model."""
        self._model = None
        self._tokenizer = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_messages(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
        mode: str,
        tone: str,
        custom_tone: str,
    ) -> list[dict]:
        if mode == "literal":
            return [
                {
                    "role": "system",
                    "content": (
                        "You are a professional translator. "
                        "Translate exactly what is given. "
                        "Output only the translation, no comments, no alternatives, no explanations."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Translate from {source_lang} to {target_lang}:\n\n{text}",
                },
            ]
        else:
            # enhanced: use custom_tone if provided, otherwise use the preset tone
            tone_instruction = custom_tone if custom_tone else tone
            return [
                {
                    "role": "system",
                    "content": (
                        f"You are a professional translator and editor. "
                        f"Translate from {source_lang} to {target_lang}. "
                        f"Tone: {tone_instruction}. "
                        f"Make the result natural and idiomatic for native speakers. "
                        f"Output only the translation, no comments."
                    ),
                },
                {
                    "role": "user",
                    "content": text,
                },
            ]
