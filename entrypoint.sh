#!/bin/bash
set -e

echo "========================================="
echo "  CobraTrade - Starting..."
echo "========================================="

# Start Freqtrade bot in background
echo "[1/2] Starting Freqtrade bot..."
freqtrade trade \
  --config /freqtrade/user_data/config.json \
  --strategy CobraStrategy \
  --db-url sqlite:////freqtrade/user_data/tradesv3.sqlite \
  --logfile /freqtrade/user_data/logs/cobratrade.log &
BOT_PID=$!

# Wait for bot to initialize
sleep 5

# Start CobraTrade API
echo "[2/2] Starting CobraTrade API on port ${PORT:-8081}..."
cd /freqtrade/user_data/cobratrade_api
python -m uvicorn main:app \
  --host 0.0.0.0 \
  --port ${PORT:-8081} \
  --log-level info &
API_PID=$!

echo "========================================="
echo "  CobraTrade is running!"
echo "  Bot: PID $BOT_PID"
echo "  API: PID $API_PID"
echo "========================================="

# Wait for any process to exit
wait -n $BOT_PID $API_PID

# Exit with status of process that exited first
exit $?
