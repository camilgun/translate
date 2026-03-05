"""
Model detection and download manager.

Scans configured search paths (up to 2 levels deep) for valid MLX models,
identified by the presence of config.json + at least one *.safetensors file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from traduttore.config import AppConfig


SUPPORTED_MODELS = [
    {
        "name": "Qwen3.5-0.8B-MLX-4bit",
        "hf_repo": "mlx-community/Qwen3.5-0.8B-MLX-4bit",
        "size_gb": 0.6,
        "description": "Fast, low quality — good for testing",
    },
    {
        "name": "Qwen3.5-9B-MLX-4bit",
        "hf_repo": "mlx-community/Qwen3.5-9B-MLX-4bit",
        "size_gb": 5.6,
        "description": "Recommended — balanced quality and speed",
        "default": True,
    },
    {
        "name": "Qwen3.5-35B-A3B-4bit",
        "hf_repo": "mlx-community/Qwen3.5-35B-A3B-4bit",
        "size_gb": 19.1,
        "description": "High quality MoE — slower, uses more RAM",
    },
]

_DEFAULT_MODEL_NAME = "Qwen3.5-9B-MLX-4bit"


@dataclass
class ModelInfo:
    name: str        # e.g. "Qwen3.5-9B-MLX-4bit"
    path: Path       # absolute local path to the model directory
    size_gb: float   # sum of *.safetensors sizes in GB
    is_default: bool # True if this is the recommended default


def _is_valid_mlx_dir(path: Path) -> bool:
    """Return True if path contains config.json and at least one .safetensors file."""
    if not (path / "config.json").exists():
        return False
    return any(path.glob("*.safetensors"))


def _compute_size_gb(path: Path) -> float:
    """Sum sizes of all .safetensors files in the directory, in GB."""
    total = sum(f.stat().st_size for f in path.glob("*.safetensors") if f.is_file())
    return total / (1024 ** 3)


def _extract_model_name(path: Path) -> str:
    """
    Best-effort extraction of a human-readable model name from a directory path.

    LM Studio: ~/.lmstudio/models/mlx-community/Qwen3.5-9B-MLX-4bit
      → "Qwen3.5-9B-MLX-4bit"

    HF hub:    ~/.cache/huggingface/hub/models--mlx-community--Qwen3.5-9B-MLX-4bit/snapshots/abc123
      → "Qwen3.5-9B-MLX-4bit"

    Project-local: ./models/Qwen3.5-9B-MLX-4bit
      → "Qwen3.5-9B-MLX-4bit"
    """
    # HF hub directories encode the repo as "models--org--name"
    # Walk up to find a parent that looks like "models--*"
    for parent in path.parents:
        if parent.name.startswith("models--"):
            # e.g. "models--mlx-community--Qwen3.5-9B-MLX-4bit"
            parts = parent.name.split("--")
            if len(parts) >= 3:
                return parts[-1]  # last segment is the model name
    return path.name


class ModelManager:
    def __init__(self, config: AppConfig) -> None:
        self._config = config

    def scan(self) -> list[ModelInfo]:
        """
        Scan all configured search paths (up to 2 levels deep) and return
        a list of valid MLX models found. Deduplicates by resolved path.
        """
        seen: set[Path] = set()
        results: list[ModelInfo] = []

        for search_root in self._config.model_search_paths:
            root = Path(search_root)
            if not root.exists():
                continue

            candidates: list[Path] = []

            # Level 1: direct children of root
            try:
                for child in root.iterdir():
                    if child.is_dir():
                        candidates.append(child)
            except PermissionError:
                continue

            # Level 2: grandchildren
            for child in list(candidates):
                try:
                    for grandchild in child.iterdir():
                        if grandchild.is_dir():
                            candidates.append(grandchild)
                except PermissionError:
                    continue

            for candidate in candidates:
                if not _is_valid_mlx_dir(candidate):
                    continue
                resolved = candidate.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)

                name = _extract_model_name(candidate)
                size_gb = _compute_size_gb(candidate)
                is_default = "9B" in name

                results.append(ModelInfo(
                    name=name,
                    path=candidate,
                    size_gb=size_gb,
                    is_default=is_default,
                ))

        return results

    def get_model_path(self, name: str) -> Path | None:
        """Return the local path for a model by name, or None if not found."""
        for model in self.scan():
            if model.name == name:
                return model.path
        return None

    def get_default(self) -> ModelInfo | None:
        """
        Return the default model (is_default=True), or the first found model,
        or None if no models are present.
        """
        models = self.scan()
        for m in models:
            if m.is_default:
                return m
        return models[0] if models else None

    def download(
        self,
        hf_repo_id: str,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> Path:
        """
        Download a model from HuggingFace Hub into the project-local models directory.

        progress_callback(downloaded_bytes, total_bytes) is called periodically
        if provided. In Session 1 (CLI), this uses HF's default tqdm display.
        Session 2 will wire this to a UI progress bar.

        Note: huggingface_hub.snapshot_download does not natively expose byte-level
        progress. The callback interface is preserved for Session 2 compatibility,
        but in Session 1 it is not invoked — HF's own tqdm output is used instead.
        """
        from huggingface_hub import snapshot_download

        # Download into the project-local models directory (last in search paths)
        local_models_dir = Path(self._config.model_search_paths[-1])
        model_name = hf_repo_id.split("/")[-1]
        target_dir = local_models_dir / model_name

        snapshot_download(
            repo_id=hf_repo_id,
            local_dir=str(target_dir),
            ignore_patterns=["*.bin"],  # skip old-format weights
        )

        return target_dir
