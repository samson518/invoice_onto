#!/bin/bash
set -e

cleanup() {
    echo "Shutting down..."
    kill $BACKEND_PID 2>/dev/null || true
    wait $BACKEND_PID 2>/dev/null || true
    exit 0
}

trap cleanup SIGTERM SIGINT

echo "Starting FastAPI backend on :8000"
cd /app
PYTHONPATH=src uv run uvicorn src.main:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

echo "Starting Vite dev server on :5173"
cd /app/web
npm run dev -- --host 0.0.0.0 &
VITE_PID=$!

wait -n
EXIT_CODE=$?

kill $BACKEND_PID $VITE_PID 2>/dev/null || true
wait 2>/dev/null || true
exit $EXIT_CODE
