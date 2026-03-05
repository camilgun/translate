#!/usr/bin/env bash
set -e

echo "==> Setting up Traduttore..."

# Check/install uv
if ! command -v uv &>/dev/null; then
    echo "==> Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    # Add uv to PATH for the rest of this script
    export PATH="$HOME/.cargo/bin:$HOME/.local/bin:$PATH"
fi

# Create venv (idempotent)
if [ ! -d ".venv" ]; then
    echo "==> Creating virtual environment..."
    uv venv .venv
else
    echo "==> Virtual environment already exists, skipping."
fi

# Install dependencies (idempotent via uv)
echo "==> Installing dependencies..."
uv pip install -e .

echo ""
echo "✓ Setup complete."
echo "  Run the app with: ./run.sh"
echo "  Check models with: python scripts/download_models.py --check"
