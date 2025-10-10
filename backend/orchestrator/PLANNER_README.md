# Planner Worker

The planner worker processes approved sessions and generates implementation plans using LLM providers.

## How It Works

1. **Triggered on Approval**: When a session is approved via `POST /session/{id}/approve`, the planner worker is automatically triggered as a background task
2. **Prompt Generation**: Creates a structured prompt from session data (title, description, constraints)
3. **LLM Call**: Sends prompt to ModelAdapter (local/openai/anthropic)
4. **Output Parsing**: Extracts plan steps, rationale, and metadata from response
5. **Storage**: Saves results to `session.output_json` with status update
6. **WebSocket Broadcast**: Streams progress to connected clients in real-time

## Automatic Mode (Integrated)

The planner runs automatically when you approve a session:

```bash
# 1. Create session
curl -X POST http://localhost:8000/action \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Add authentication",
    "description": "Implement JWT auth with login/signup",
    "model_hint": "local"
  }'

# 2. Connect WebSocket to watch progress
wscat -c ws://localhost:8000/ws/session/<SESSION_ID>/events

# 3. Approve (triggers planner automatically)
curl -X POST http://localhost:8000/session/<SESSION_ID>/approve \
  -H "Content-Type: application/json" \
  -d '{"approved_by":"user"}'

# WebSocket will stream:
# [Planner] Analyzing task: Add authentication
# [Planner] Generated prompt (1523 chars)
# [Planner] Calling local model...
# [Planner] Generated plan with 5 steps
# [Planner] Cost: $0.0000
# Status: completed - Planning complete!
```

## Manual Mode (CLI Worker)

You can also run the planner as a standalone CLI worker:

### Single-Shot Mode

Process all approved sessions once and exit:

```bash
cd backend/orchestrator
python -m workers.planner_worker --once

# Output:
# [Planner Worker] Running in single-shot mode
# Found 2 approved session(s)
#
# [Planner] Processing session abc123...
#   Title: Add authentication
#   Model: local
#   Prompt length: 1523 chars
#   Model: local-stub-v1
#   Cost: $0.0000
#   ✓ Session abc123 completed
#
# Processed 2 session(s)
```

### Continuous Mode

Run continuously, polling for approved sessions:

```bash
python -m workers.planner_worker --continuous --poll-interval 5

# Output:
# [Planner Worker] Running in continuous mode (poll every 5s)
# Press Ctrl+C to stop
#
# [12:30:15] No sessions to process
# [12:30:20] No sessions to process
# [12:30:25] Found 1 session(s)
#
# [Planner] Processing session def456...
#   ...
```

### CLI Options

```bash
python -m workers.planner_worker --help

Options:
  --once                Process sessions once and exit
  --continuous         Run continuously (polling mode)
  --poll-interval INT  Polling interval in seconds (default: 5)
  --provider STR       Model provider: local, openai, anthropic (default: local)
  --dry-run            Don't update database, just simulate
```

### Examples

**Dry run (simulation)**:
```bash
python -m workers.planner_worker --once --dry-run
```

**Use OpenAI**:
```bash
export OPENAI_API_KEY=sk-...
python -m workers.planner_worker --once --provider openai
```

**Continuous with 10-second polling**:
```bash
python -m workers.planner_worker --continuous --poll-interval 10
```

## Prompt Template

The planner uses a structured prompt template defined in `prompts/planner_prompt.py`:

```python
from prompts.planner_prompt import render_planner_prompt

# Generates prompt like:
"""
You are a software engineering planner assistant.

# Task
**Title:** Add authentication
**Description:** Implement JWT auth...

# Constraints
- Allowed files: *.py
- Maximum patch size: 100.0 KB

# Instructions
Provide a structured plan with:
1. Analysis
2. Implementation Steps
3. Files to Modify/Create
4. Tests to Add/Update
5. Potential Risks
6. Estimated Complexity
...
"""
```

### Advanced Prompts

Include repository context:

```python
from prompts.planner_prompt import render_planner_prompt_with_context

prompt = render_planner_prompt_with_context(
    session,
    repo_snapshot={
        "auth/views.py": "# Current code...",
        "auth/models.py": "# Current models..."
    },
    failing_tests=["test_login_required", "test_jwt_validation"]
)
```

## Output Schema

The planner stores results in `session.output_json`:

```json
{
  "plan_text": "Full plan text from LLM...",
  "model": "local-stub-v1",
  "provider": "local",
  "usage": {
    "prompt_tokens": 150,
    "completion_tokens": 300
  },
  "timestamp": "2025-01-10T12:30:45.123456",
  "plan_steps": [
    "Create authentication models and database schema",
    "Implement JWT token generation and validation",
    "Add login and signup API endpoints",
    "Add authentication middleware",
    "Write unit and integration tests"
  ],
  "suggested_patches": [],
  "confidence": 0.8,
  "rationale": "The task requires implementing JWT-based authentication..."
}
```

## Testing End-to-End

Use the provided test script:

```bash
# Start orchestrator
docker-compose up -d

# Run test
python test_planner_flow.py

# Output shows complete flow:
# 1. Create session
# 2. Connect WebSocket
# 3. Approve session
# 4. Stream planner events
# 5. Get final result with plan
```

## WebSocket Event Stream

When planner runs, clients receive these events:

```javascript
// Event types:
{type: 'status', status: 'processing', message: 'Starting planner...'}
{type: 'log', message: '[Planner] Analyzing task: Add authentication'}
{type: 'log', message: '[Planner] Generated prompt (1523 chars)'}
{type: 'log', message: '[Planner] Calling local model...'}
{type: 'log', message: '[Planner] Generated plan with 5 steps'}
{type: 'log', message: '[Planner] Cost: $0.0000'}
{type: 'status', status: 'completed', message: 'Planning complete!'}
```

## Integration with Executor

After planner completes, the executor worker (Milestone 3) will:

1. Read `session.output_json.plan_steps`
2. Generate patches based on the plan
3. Apply patches in sandbox
4. Run tests
5. Report results

## Customization

### Custom Prompt Templates

Edit `prompts/planner_prompt.py` to customize prompts:

```python
def render_planner_prompt(session) -> str:
    # Your custom prompt logic
    return f"""
    Custom prompt for {session.title}
    ...
    """
```

### Custom Output Parsing

Edit `workers/planner_worker.py`:

```python
def _parse_planner_output(self, response):
    # Extract structured JSON if model supports it
    import json
    try:
        return json.loads(response["text"])
    except:
        # Fallback to text parsing
        return {"plan_text": response["text"], ...}
```

### Provider Configuration

Set via environment or CLI:

```bash
# Environment
export MODEL_PROVIDER=anthropic
export ANTHROPIC_API_KEY=sk-ant-...

# CLI
python -m workers.planner_worker --provider anthropic --once
```

## Troubleshooting

### Planner Not Running

**Symptom**: Session stays in "approved" status, planner doesn't run

**Solutions**:
1. Check orchestrator logs: `docker-compose logs orchestrator`
2. Verify background task is added in approve endpoint
3. Run planner manually: `python -m workers.planner_worker --once`

### WebSocket Not Receiving Events

**Symptom**: WebSocket connects but no planner logs appear

**Solutions**:
1. Check WebSocket connection: `wscat -c ws://localhost:8000/ws/session/<ID>/events`
2. Verify session exists: `curl http://localhost:8000/session/<ID>`
3. Check if planner completed before WebSocket connected

### Model Adapter Errors

**Symptom**: Session fails with adapter error

**Solutions**:
1. Check prompt size: Must be < 100 KB
2. Verify API keys if using external providers
3. Check model adapter logs in planner output

## Next: Executor Worker (Milestone 3)

After planner generates a plan:

1. Executor reads `plan_steps` from `output_json`
2. Generates code patches
3. Applies in sandbox git branch
4. Runs tests in Docker
5. Reports success/failure via WebSocket

See `EXECUTOR_README.md` (coming in Milestone 3)
