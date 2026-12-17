#!/bin/zsh
# One-time setup:  ./setup.sh
cd "$(dirname "$0")"
[ -f .env ] || cp .env.example .env
# reuse keys you already have in the trading bot
for k in ANTHROPIC_API_KEY TELEGRAM_TOKEN TELEGRAM_CHAT_ID; do
  if ! grep -q "^$k=." .env && [ -f ../forex-bot/.env ] && grep -q "^$k=." ../forex-bot/.env; then
    v=$(grep "^$k=" ../forex-bot/.env | head -1 | cut -d= -f2-)
    grep -v "^$k=" .env > .env.tmp && mv .env.tmp .env && echo "$k=$v" >> .env
    echo "  copied $k from forex-bot"
  fi
done
python3.12 -m venv .venv 2>/dev/null || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
python3 -m playwright install chromium
echo "\nRunning the offline self-test..."
SHIPDAILY_MOCK=1 python3 tests/test_offline.py | tail -1
rm -rf runs/* data/history.json data/problems.json
echo "\n✅ Ready.  source .venv/bin/activate && python3 run.py"
