#!/usr/bin/env python3
"""
Standalone CLI for downloading Traduttore MLX models.

Usage:
    python scripts/download_models.py               # interactive: pick a model
    python scripts/download_models.py --model 9B    # download the 9B model directly
    python scripts/download_models.py --list        # list available models and exit
    python scripts/download_models.py --check       # show which models are present
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running this script directly without `pip install -e .`
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from traduttore.config import load as load_config
from traduttore.core.model_manager import ModelManager, SUPPORTED_MODELS


def progress_bar(downloaded: int, total: int, width: int = 40) -> None:
    pct = downloaded / total if total else 0
    filled = int(width * pct)
    bar = "█" * filled + "░" * (width - filled)
    print(f"\r[{bar}] {pct:.0%}", end="", flush=True)


def cmd_list() -> None:
    print("Available models:")
    for m in SUPPORTED_MODELS:
        default_tag = " [default]" if m.get("default") else ""
        print(f"  {m['name']}{default_tag}")
        print(f"    {m['description']}")
        print(f"    Size: ~{m['size_gb']:.1f} GB  |  HF: {m['hf_repo']}")
        print()


def cmd_check() -> None:
    cfg = load_config()
    mm = ModelManager(cfg)
    found = mm.scan()

    if not found:
        print("No models found in search paths:")
        for p in cfg.model_search_paths:
            print(f"  {p}")
        print("\nRun with --list to see available models, or --model <name> to download.")
        return

    print(f"Found {len(found)} model(s):\n")
    for m in found:
        default_tag = " [default]" if m.is_default else ""
        print(f"  {m.name}{default_tag}")
        print(f"    Path: {m.path}")
        print(f"    Size: {m.size_gb:.2f} GB")
        print()

    # Show which supported models are missing
    found_names = {m.name for m in found}
    missing = [m for m in SUPPORTED_MODELS if m["name"] not in found_names]
    if missing:
        print("Not yet downloaded:")
        for m in missing:
            print(f"  {m['name']}  (~{m['size_gb']:.1f} GB)")


def cmd_download(name_fragment: str) -> None:
    cfg = load_config()
    mm = ModelManager(cfg)

    # Match by fragment (case-insensitive)
    matches = [
        m for m in SUPPORTED_MODELS
        if name_fragment.lower() in m["name"].lower()
    ]

    if not matches:
        print(f"No model matching '{name_fragment}'. Run --list to see available models.")
        sys.exit(1)

    if len(matches) > 1:
        print(f"Ambiguous match for '{name_fragment}'. Did you mean:")
        for m in matches:
            print(f"  {m['name']}")
        sys.exit(1)

    target = matches[0]

    # Check if already present
    existing = mm.get_model_path(target["name"])
    if existing:
        print(f"Model '{target['name']}' is already present at:\n  {existing}")
        return

    print(f"Downloading '{target['name']}' (~{target['size_gb']:.1f} GB) from HuggingFace...")
    print("This may take a while depending on your connection.\n")

    mm.download(target["hf_repo"])
    print(f"\n✓ '{target['name']}' downloaded successfully.")


def cmd_interactive() -> None:
    cfg = load_config()
    mm = ModelManager(cfg)
    found_names = {m.name for m in mm.scan()}

    print("=== Traduttore Model Downloader ===\n")
    print("Available models:\n")

    for i, m in enumerate(SUPPORTED_MODELS, 1):
        status = "✓ installed" if m["name"] in found_names else "not installed"
        default_tag = " [default]" if m.get("default") else ""
        print(f"  {i}. {m['name']}{default_tag}  —  {status}")
        print(f"     {m['description']}  (~{m['size_gb']:.1f} GB)")
        print()

    try:
        choice = input("Enter number to download (or q to quit): ").strip()
    except (KeyboardInterrupt, EOFError):
        print("\nAborted.")
        return

    if choice.lower() == "q":
        return

    try:
        idx = int(choice) - 1
        if idx < 0 or idx >= len(SUPPORTED_MODELS):
            raise ValueError
    except ValueError:
        print("Invalid choice.")
        sys.exit(1)

    target = SUPPORTED_MODELS[idx]

    if target["name"] in found_names:
        print(f"\n'{target['name']}' is already installed.")
        return

    print(f"\nDownloading '{target['name']}'...\n")
    mm.download(target["hf_repo"])
    print(f"\n✓ Done.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download Traduttore MLX models from HuggingFace."
    )
    parser.add_argument("--list", action="store_true", help="List available models and exit")
    parser.add_argument("--check", action="store_true", help="Show which models are present locally")
    parser.add_argument("--model", metavar="NAME", help="Download a model by name or fragment (e.g. '9B')")

    args = parser.parse_args()

    if args.list:
        cmd_list()
    elif args.check:
        cmd_check()
    elif args.model:
        cmd_download(args.model)
    else:
        cmd_interactive()


if __name__ == "__main__":
    main()
