#!/bin/bash
set -e

echo "========================================="
echo "  CobraTrade - Starting..."
echo "========================================="

# Start the worker (API + Trading Engine)
echo "Starting CobraTrade Worker..."
cd /app
python worker.py
