#!/bin/bash
#
# Run the hybrid-lab system locally without Docker
#
# This script demonstrates the full system with:
# - Backend API server
# - Mock Celery worker (integrated mode)
#

set -e

cd "$(dirname "$0")"

echo "============================================"
echo "Hybrid AI Lab - Local Development Mode"
echo "============================================"
echo ""
echo "Running without Redis/Celery (integrated mode)"
echo "All tasks will execute synchronously"
echo ""

# Check if backend is already running
if lsof -i :8000 >/dev/null 2>&1; then
    echo "⚠️  Port 8000 is already in use"
    echo "   Killing existing process..."
    pkill -f "uvicorn backend.app.main" || true
    sleep 2
fi

echo "Starting backend server..."
echo ""
echo "Backend will be available at:"
echo "  - API: http://localhost:8000"
echo "  - Docs: http://localhost:8000/docs"
echo ""
echo "Press Ctrl+C to stop"
echo ""

# Run backend
python -m backend.app
