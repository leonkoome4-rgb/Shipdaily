#!/bin/bash
# One-time setup:  ./setup.sh   (safe to run again: it rebuilds the Python environment from scratch)
set -e
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env

# reuse keys you already have in the trading bot
for k in ANTHROPIC_API_KEY TELEGRAM_TOKEN TELEGRAM_CHAT_ID; do
  if ! grep -q "^$k=." .env && [ -f ../forex-bot/.env ] && grep -q "^$k=." ../forex-bot/.env; then
    v=$(grep "^$k=" ../forex-bot/.env | head -1 | cut -d= -f2-)
    grep -v "^$k=" .env > .env.tmp || true
    mv .env.tmp .env
    echo "$k=$v" >> .env
    echo "  copied $k from forex-bot"
  fi
done

PY=$(command -v python3.12 || command -v python3)
echo "Creating a fresh Python environment with $PY ..."
"$PY" -m venv --clear .venv
VPY=.venv/bin/python
"$VPY" -m pip install -q --upgrade pip
"$VPY" -m pip install -q -r requirements.txt
"$VPY" -m playwright install chromium

echo
echo "Running the offline self-test..."
SHIPDAILY_MOCK=1 "$VPY" tests/test_offline.py | tail -1

# clean up what the self-test made
find runs -mindepth 1 -maxdepth 1 -exec rm -rf {} + 2>/dev/null || true
rm -f data/history.json data/problems.json

echo
echo "Ready. Now run:"
echo "  source .venv/bin/activate"
echo "  python3 run.py"
