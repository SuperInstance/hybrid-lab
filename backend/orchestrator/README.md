# Orchestrator Service

Multi-agent workflow orchestration platform with FastAPI + PostgreSQL + WebSocket streaming.

## Overview

The Orchestrator is a microservice that manages AI-powered task sessions with:

- **Session Management**: Create, track, and approve task sessions
- **Real-time Streaming**: WebSocket events for live updates
- **Model Adapter**: Pluggable LLM provider system (OpenAI, Anthropic, local)
- **Safety Controls**: File size limits, prompt redaction, budget tracking
- **Audit Trail**: Full provenance and cost tracking

## Quick Start (WSL)

### Prerequisites

- Python 3.10+
- Docker Desktop (running)
- Git

### 1. Clone and Setup

```bash
cd ~/agent/hybrid-lab/backend/orchestrator

# Run the automated setup script
chmod +x setup.sh
./setup.sh
```

This script will:
- Create virtual environment
- Install dependencies
- Configure environment variables
- Start Docker Compose (Postgres + API)
- Run tests

### 2. Verify Installation

Check that services are running:

```bash
# Check health
curl http://localhost:8000/health

# Expected output:
# {"ok": true, "database": "healthy", "timestamp": "..."}
```

View API documentation:
```bash
open http://localhost:8000/docs
```

## API Endpoints

### POST /action
Create a new session.

```bash
curl -X POST http://localhost:8000/action \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Add authentication feature",
    "description": "Implement JWT-based authentication",
    "model_hint": "claude",
    "allowed_files": ["*.py"],
    "max_patch_size": 100.0
  }'
```

**Response (201)**:
```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "created",
  "message": "Session created successfully"
}
```

### GET /session/{id}
Get session details.

```bash
curl http://localhost:8000/session/550e8400-e29b-41d4-a716-446655440000
```

**Response (200)**:
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "created",
  "title": "Add authentication feature",
  "description": "Implement JWT-based authentication",
  "model_hint": "claude",
  "prompt": null,
  "output_json": null,
  "cost_estimate": 0.0,
  "approved": false,
  "created_at": "2025-01-10T12:00:00",
  "updated_at": "2025-01-10T12:00:00"
}
```

### POST /session/{id}/approve
Approve a session for execution.

```bash
curl -X POST http://localhost:8000/session/550e8400-e29b-41d4-a716-446655440000/approve \
  -H "Content-Type: application/json" \
  -d '{"approved_by": "user@example.com"}'
```

**Response (200)**:
```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "approved",
  "message": "Session approved successfully"
}
```

### WebSocket /ws/session/{id}/events
Stream session events in real-time.

**JavaScript Example**:
```javascript
const ws = new WebSocket('ws://localhost:8000/ws/session/550e8400-e29b-41d4-a716-446655440000/events');

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log(`[${data.type}]`, data.message);
};

// Event types: 'connected', 'status', 'log', 'complete'
```

**Python Example**:
```python
import websockets
import asyncio
import json

async def listen():
    uri = "ws://localhost:8000/ws/session/550e8400-e29b-41d4-a716-446655440000/events"
    async with websockets.connect(uri) as ws:
        async for message in ws:
            event = json.loads(message)
            print(f"[{event['type']}] {event.get('message', '')}")

asyncio.run(listen())
```

## Verification Checklist

Run these commands in WSL to verify the complete system:

### ✓ Step 1: Setup and Start Services
```bash
cd ~/agent/hybrid-lab/backend/orchestrator
./setup.sh
```

Expected: All services start successfully, tests pass.

### ✓ Step 2: Health Check
```bash
curl http://localhost:8000/health
```

Expected: `{"ok": true, "database": "healthy", ...}`

### ✓ Step 3: Create Session
```bash
curl -X POST http://localhost:8000/action \
  -H "Content-Type: application/json" \
  -d '{"title":"test","description":"quick test","model_hint":"claude"}'
```

Expected: `201` status with `session_id` in response.

### ✓ Step 4: Get Session
```bash
# Use session_id from Step 3
curl http://localhost:8000/session/<SESSION_ID>
```

Expected: `200` status with session details, `status: "created"`.

### ✓ Step 5: Approve Session
```bash
curl -X POST http://localhost:8000/session/<SESSION_ID>/approve \
  -H "Content-Type: application/json" \
  -d '{"approved_by":"test_user"}'
```

Expected: `200` status, `status: "approved"`.

### ✓ Step 6: WebSocket Events
```bash
# In one terminal, connect to WebSocket (using wscat)
npm install -g wscat
wscat -c ws://localhost:8000/ws/session/<SESSION_ID>/events

# In another terminal, emit test event
curl -X POST http://localhost:8000/session/<SESSION_ID>/emit-event?message=Hello

# Expected: WebSocket receives {"type":"log","message":"Hello",...}
```

### ✓ Step 7: Run Tests
```bash
pytest tests/test_api.py -v
```

Expected: All tests pass.

## Project Structure

```
backend/orchestrator/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app with endpoints
│   ├── config.py            # Settings and environment config
│   ├── db.py                # Database connection
│   ├── models.py            # SQLAlchemy models + Pydantic schemas
│   ├── crud.py              # Database operations
│   └── adapters/
│       ├── __init__.py
│       └── model_adapter.py # LLM provider adapter (stub)
├── tests/
│   └── test_api.py          # Pytest unit tests
├── compose/
│   └── .env.example         # Environment variables template
├── Dockerfile               # Container definition
├── docker-compose.yml       # Service orchestration
├── requirements.txt         # Python dependencies
├── setup.sh                 # Automated setup script
├── FRONTEND_INTEGRATION.md  # React integration guide
└── README.md                # This file
```

## Configuration

### Environment Variables

Copy `compose/.env.example` to `compose/.env` and configure:

```bash
# Database
POSTGRES_USER=orchestrator
POSTGRES_PASSWORD=orchestrator123
POSTGRES_DB=orchestrator_db

# API
API_PORT=8000
MODEL_PROVIDER=local  # or openai, anthropic

# API Keys (for production)
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...

# Security
SECRET_KEY=your-secret-key-here
```

### Development vs Production

**Development** (default):
- Uses `.env` file
- API reload enabled
- Stub model adapter
- In-memory features

**Production**:
```bash
# Set environment
export ENVIRONMENT=production

# Use real database URL
export DATABASE_URL=postgresql://user:pass@db.example.com/orchestrator

# Use real API keys
export OPENAI_API_KEY=sk-...

# Strong secret key
export SECRET_KEY=$(openssl rand -hex 32)
```

## Docker Commands

```bash
# Start services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down

# Restart services
docker-compose restart

# Access Postgres
docker exec -it orchestrator-postgres psql -U orchestrator -d orchestrator_db

# Access API container
docker exec -it orchestrator-api bash
```

## Development Workflow

### 1. Make Code Changes

Edit files in `app/`:
```bash
# The API will auto-reload (if API_RELOAD=true in .env)
```

### 2. Run Tests

```bash
# Run all tests
pytest tests/ -v

# Run specific test
pytest tests/test_api.py::TestActionEndpoint::test_create_action_minimal -v

# Run with coverage
pytest tests/ --cov=app --cov-report=html
```

### 3. Database Migrations

(Alembic setup - optional for now)

```bash
# Initialize Alembic
alembic init migrations

# Create migration
alembic revision --autogenerate -m "Add new column"

# Apply migration
alembic upgrade head
```

## Model Adapter

The `ModelAdapter` is a pluggable system for LLM providers.

### Current Implementation (Stub)

```python
from app.adapters.model_adapter import ModelAdapter

adapter = ModelAdapter(provider="local")
response = adapter.send(
    prompt="Plan a feature to add authentication",
    context={"task_type": "feature_planning"},
    model_hint="local-v1"
)

print(response["text"])
```

### Swap for Production

1. **OpenAI**:
   ```python
   # In model_adapter.py, implement _send_openai():
   from openai import OpenAI

   client = OpenAI(api_key=self.api_key)
   response = client.chat.completions.create(
       model="gpt-4",
       messages=[{"role": "user", "content": prompt}]
   )
   return {"text": response.choices[0].message.content, ...}
   ```

2. **Anthropic**:
   ```python
   # In model_adapter.py, implement _send_anthropic():
   import anthropic

   client = anthropic.Anthropic(api_key=self.api_key)
   message = client.messages.create(
       model="claude-3-5-sonnet-20241022",
       messages=[{"role": "user", "content": prompt}]
   )
   return {"text": message.content[0].text, ...}
   ```

### Safety Features

- **File Size Limit**: 32 KB max (configurable)
- **Prompt Redaction**: Removes API keys, passwords, emails, etc.
- **Budget Enforcement**: Track and limit monthly costs
- **Audit Logging**: Full provenance of all LLM calls

## Frontend Integration

See [FRONTEND_INTEGRATION.md](./FRONTEND_INTEGRATION.md) for complete React integration guide.

**Quick snippet**:

```javascript
// Create session
const response = await fetch('http://localhost:8000/action', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    title: 'Add feature',
    description: 'Implement new feature',
    model_hint: 'claude'
  })
});

const { session_id } = await response.json();

// Connect to WebSocket
const ws = new WebSocket(`ws://localhost:8000/ws/session/${session_id}/events`);

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);

  if (data.type === 'log') {
    console.log(data.message);
  } else if (data.type === 'status') {
    updateUI(data.status);
  }
};
```

## Troubleshooting

### Docker Compose Won't Start

```bash
# Check Docker is running
docker info

# Check logs
docker-compose logs

# Rebuild containers
docker-compose down
docker-compose build --no-cache
docker-compose up -d
```

### Database Connection Errors

```bash
# Check Postgres is healthy
docker exec orchestrator-postgres pg_isready -U orchestrator

# Access Postgres directly
docker exec -it orchestrator-postgres psql -U orchestrator -d orchestrator_db

# Recreate database
docker-compose down -v  # CAUTION: Deletes data
docker-compose up -d
```

### API Not Responding

```bash
# Check API logs
docker-compose logs orchestrator

# Restart API
docker-compose restart orchestrator

# Access container
docker exec -it orchestrator-api bash
python -c "from app.db import check_db_connection; print(check_db_connection())"
```

### WebSocket Connection Fails

- Check CORS settings in `app/config.py`
- Verify firewall allows WebSocket connections
- Use `wscat` to test: `wscat -c ws://localhost:8000/ws/session/<id>/events`

## Next Steps

### Milestone 2: Planner Worker
- Implement worker that processes approved sessions
- Send planning prompts to ModelAdapter
- Store planner output in `session.output_json`

### Milestone 3: Executor Worker
- Apply patches in sandbox git environment
- Run tests in Docker
- Report results via WebSocket

### Milestone 4: UI Dashboard
- Full-featured React dashboard
- Session list, filters, search
- Diff viewer for patches
- Approve/reject workflow

## Security Notes

### Secrets Management

**NEVER commit real API keys!**

✓ **Correct**:
- Use `.env` files (add to `.gitignore`)
- Use environment variables in production
- Use secrets managers (AWS Secrets Manager, HashiCorp Vault)

✗ **Wrong**:
- Hardcoding keys in code
- Committing `.env` with real keys
- Sharing keys in chat/email

### Production Checklist

- [ ] Change `SECRET_KEY` from default
- [ ] Use strong database passwords
- [ ] Enable HTTPS/TLS
- [ ] Configure firewall rules
- [ ] Set up API rate limiting
- [ ] Enable audit logging
- [ ] Use managed database service
- [ ] Implement authentication (JWT)
- [ ] Set up monitoring and alerts

## License

MIT

## Support

For issues, see the project repository or contact the development team.
