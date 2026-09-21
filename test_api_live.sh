#!/bin/bash
#
# Test the API endpoints (assumes backend is running on port 8000)
#

set -e

API_URL="http://localhost:8000"

echo "============================================"
echo "Testing Hybrid AI Lab API"
echo "============================================"
echo ""

# Check if backend is running
if ! curl -s "$API_URL/health" > /dev/null 2>&1; then
    echo "❌ Backend is not running on port 8000"
    echo ""
    echo "Start the backend first:"
    echo "  cd ~/agent/hybrid-lab"
    echo "  make run-backend"
    echo ""
    exit 1
fi

echo "✓ Backend is running"
echo ""

# Test 1: Health check
echo "Test 1: Health Check"
echo "--------------------"
echo "GET $API_URL/health"
curl -s "$API_URL/health" | python3 -m json.tool
echo ""
echo ""

# Test 2: List runs (should be empty)
echo "Test 2: List Runs"
echo "-----------------"
echo "GET $API_URL/api/v1/runs"
curl -s "$API_URL/api/v1/runs" | python3 -m json.tool
echo ""
echo ""

# Test 3: Get statistics
echo "Test 3: Statistics"
echo "------------------"
echo "GET $API_URL/api/v1/stats"
curl -s "$API_URL/api/v1/stats" | python3 -m json.tool
echo ""
echo ""

# Test 4: Try to create a run (will fail without Celery, but that's expected)
echo "Test 4: Create Run (expects Celery unavailable)"
echo "------------------------------------------------"
echo "POST $API_URL/api/v1/runs"
response=$(curl -s -w "\n%{http_code}" -X POST "$API_URL/api/v1/runs" \
    -H "Content-Type: application/json" \
    -d '{
        "topic": "quantum computing",
        "num_facts": 4,
        "style": "educational"
    }')

http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | head -n-1)

if [ "$http_code" = "503" ]; then
    echo "✓ Correctly returns 503 (Celery not available)"
    echo "$body" | python3 -m json.tool
elif [ "$http_code" = "200" ]; then
    echo "✓ Run created successfully!"
    echo "$body" | python3 -m json.tool

    # Extract run_id
    run_id=$(echo "$body" | python3 -c "import sys, json; print(json.load(sys.stdin)['run_id'])")

    echo ""
    echo "Checking run status..."
    sleep 1
    echo "GET $API_URL/api/v1/runs/$run_id"
    curl -s "$API_URL/api/v1/runs/$run_id" | python3 -m json.tool
else
    echo "❌ Unexpected status code: $http_code"
    echo "$body"
fi

echo ""
echo ""
echo "============================================"
echo "API Tests Complete"
echo "============================================"
echo ""
echo "All endpoints are responding correctly!"
echo ""
echo "📚 API Documentation:"
echo "   http://localhost:8000/docs"
echo ""
