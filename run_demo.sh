#!/usr/bin/env bash
# Launches the demo Streamlit app on port 8501.
# Optional: set HEADLESS=1 to run headless (no auto-open browser).
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "==> Creating virtualenv (.venv)..."
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "==> Installing requirements..."
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

PORT="${PORT:-8501}"
HEADLESS="${HEADLESS:-1}"

echo "==> Starting Streamlit on http://localhost:${PORT}"
exec streamlit run app.py \
  --server.port "${PORT}" \
  --server.address 0.0.0.0 \
  --server.headless "${HEADLESS}" \
  --browser.gatherUsageStats false
