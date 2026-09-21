#!/bin/bash
#
# Setup script for orchestrator service in WSL
#
# This script:
# 1. Creates virtual environment
# 2. Installs dependencies
# 3. Sets up environment variables
# 4. Starts Docker Compose
# 5. Runs tests
#
# Usage: ./setup.sh
#

set -e

echo "=========================================="
echo "Orchestrator Setup Script"
echo "=========================================="
echo ""

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Step 1: Create virtual environment
echo "Step 1: Creating virtual environment..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
    echo "✓ Virtual environment created"
else
    echo "✓ Virtual environment already exists"
fi

# Activate venv
source venv/bin/activate

# Step 2: Install dependencies
echo ""
echo "Step 2: Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt
echo "✓ Dependencies installed"

# Step 3: Setup environment file
echo ""
echo "Step 3: Setting up environment variables..."
if [ ! -f "compose/.env" ]; then
    cp compose/.env.example compose/.env
    echo "✓ Created compose/.env from .env.example"
    echo "  Edit compose/.env to configure database and API keys"
else
    echo "✓ compose/.env already exists"
fi

# Step 4: Start Docker Compose
echo ""
echo "Step 4: Starting Docker Compose..."
echo "  This will start Postgres and the orchestrator API"

# Load environment variables
if [ -f "compose/.env" ]; then
    export $(cat compose/.env | grep -v '^#' | xargs)
fi

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker is not running!"
    echo "   Start Docker Desktop and try again"
    exit 1
fi

# Start services
docker-compose up -d

echo "✓ Docker Compose started"

# Wait for Postgres to be healthy
echo ""
echo "Waiting for Postgres to be ready..."
max_wait=30
wait_count=0

while ! docker exec orchestrator-postgres pg_isready -U orchestrator > /dev/null 2>&1; do
    sleep 1
    wait_count=$((wait_count + 1))

    if [ $wait_count -ge $max_wait ]; then
        echo "❌ Postgres failed to start within ${max_wait} seconds"
        docker-compose logs postgres
        exit 1
    fi
done

echo "✓ Postgres is ready"

# Wait for API to be healthy
echo ""
echo "Waiting for API to be ready..."
max_wait=30
wait_count=0

while ! curl -s http://localhost:8000/health > /dev/null 2>&1; do
    sleep 1
    wait_count=$((wait_count + 1))

    if [ $wait_count -ge $max_wait ]; then
        echo "❌ API failed to start within ${max_wait} seconds"
        docker-compose logs orchestrator
        exit 1
    fi
done

echo "✓ API is ready"

# Step 5: Run tests
echo ""
echo "Step 5: Running tests..."
pytest tests/test_api.py -v

echo ""
echo "=========================================="
echo "Setup Complete!"
echo "=========================================="
echo ""
echo "Services running:"
echo "  - Postgres: localhost:5432"
echo "  - API: http://localhost:8000"
echo "  - API Docs: http://localhost:8000/docs"
echo ""
echo "Useful commands:"
echo "  - View logs: docker-compose logs -f"
echo "  - Stop services: docker-compose down"
echo "  - Restart: docker-compose restart"
echo "  - Run tests: pytest tests/ -v"
echo ""
echo "Next steps:"
echo "  1. Test POST /action:"
echo "     curl -X POST http://localhost:8000/action -H 'Content-Type: application/json' -d '{\"title\":\"test\",\"description\":\"quick test\",\"model_hint\":\"claude\"}'"
echo ""
echo "  2. Get session (use session_id from above):"
echo "     curl http://localhost:8000/session/<session_id>"
echo ""
echo "  3. Approve session:"
echo "     curl -X POST http://localhost:8000/session/<session_id>/approve -H 'Content-Type: application/json' -d '{\"approved_by\":\"user\"}'"
echo ""
echo "  4. Test WebSocket (see frontend snippet in README.md)"
echo ""
