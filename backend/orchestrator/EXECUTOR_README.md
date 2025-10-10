# Executor Worker - Milestone 3

The executor worker processes completed planner sessions, generates code patches, applies them in a git sandbox, runs tests, and reports results.

## How It Works

1. **Triggered After Planning**: When a planner session completes, you can trigger the executor via `POST /session/{id}/execute`
2. **Code Generation**: Reads plan_steps from planner output and generates complete code files using LLM
3. **Git Sandbox**: Creates isolated git repository for safe patch application
4. **Patch Application**: Writes generated files to sandbox and commits them
5. **Test Execution**: Runs pytest in sandbox to verify generated code
6. **Result Storage**: Saves patches, test results, and sandbox path to `session.output_json`
7. **WebSocket Broadcast**: Streams progress to connected clients in real-time

## Automatic Mode (Integrated)

The executor runs automatically when you execute a completed planner session:

```bash
# 1. Create session
curl -X POST http://localhost:8000/action \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Create calculator module",
    "description": "Implement calculator.py with add, subtract, multiply, divide and tests",
    "model_hint": "local"
  }'

# 2. Connect WebSocket to watch progress
wscat -c ws://localhost:8000/ws/session/<SESSION_ID>/events

# 3. Approve (triggers planner)
curl -X POST http://localhost:8000/session/<SESSION_ID>/approve \
  -H "Content-Type: application/json" \
  -d '{"approved_by":"user"}'

# Wait for planner to complete...

# 4. Execute (triggers executor)
curl -X POST http://localhost:8000/session/<SESSION_ID>/execute

# WebSocket will stream:
# [Executor] Implementing: Create calculator module
# [Executor] [1/4] Generating code patches...
# [Executor] Generated prompt (1850 chars)
# [Executor] Calling local model...
# [Executor] Generated 2 patch(es)
# [Executor] [2/4] Creating git sandbox...
# [Executor] Sandbox: /tmp/executor_ws_abc123/session_<ID>
# [Executor] [3/4] Applying patches...
# [Executor] Applied 2 patch(es)
# [Executor] [4/4] Running tests...
# [Executor] Tests: passed
# [Executor] Passed: 4, Failed: 0
# [Executor] Execution complete!
# Status: completed - Execution completed
```

## Manual Mode (CLI Worker)

You can also run the executor as a standalone CLI worker:

### Single-Shot Mode

Process all completed planner sessions once and exit:

```bash
cd backend/orchestrator
python -m workers.executor_worker --once

# Output:
# Executor Worker initialized:
#   Provider: local
#   Workspace: /tmp/executor_ws_xyz789
#   Dry run: False
#
# [Executor Worker] Running in single-shot mode
# Found 1 session(s) ready for execution
#
# [Executor] Processing session abc123...
#   Title: Create calculator module
#   Plan steps: 5
#   [1/4] Generating patches...
#   ✓ Generated 2 patch(es)
#   [2/4] Creating git sandbox...
#   ✓ Sandbox: /tmp/executor_ws_xyz789/session_abc123
#   [3/4] Applying patches...
#   ✓ Applied 2 patch(es)
#   [4/4] Running tests...
#   ✓ Tests: passed
#     Passed: 4
#     Failed: 0
#   ✓ Session abc123 completed with status: completed
#
# Processed 1 session(s)
```

### Continuous Mode

Run continuously, polling for completed sessions:

```bash
python -m workers.executor_worker --continuous --poll-interval 10

# Output:
# [Executor Worker] Running in continuous mode (poll every 10s)
# Press Ctrl+C to stop
#
# [12:30:15] Checking for sessions...
# [12:30:15] No sessions to process
# [12:30:25] Checking for sessions...
# Found 1 session(s) ready for execution
#
# [Executor] Processing session def456...
#   ...
```

### CLI Options

```bash
python -m workers.executor_worker --help

Options:
  --once                Process sessions once and exit
  --continuous         Run continuously (polling mode)
  --poll-interval INT  Polling interval in seconds (default: 5)
  --provider STR       Model provider: local, openai, anthropic (default: local)
  --dry-run            Don't update database, just simulate
  --workspace PATH     Workspace directory for git sandboxes
```

### Examples

**Dry run (simulation)**:
```bash
python -m workers.executor_worker --once --dry-run
```

**Use OpenAI**:
```bash
export OPENAI_API_KEY=sk-...
python -m workers.executor_worker --once --provider openai
```

**Custom workspace**:
```bash
python -m workers.executor_worker --once --workspace /tmp/my_workspace
```

**Continuous with 30-second polling**:
```bash
python -m workers.executor_worker --continuous --poll-interval 30
```

## Prompt Template

The executor uses a structured prompt template defined in `prompts/executor_prompt.py`:

```python
from prompts.executor_prompt import render_executor_prompt

# Generates prompt like:
"""
You are a software engineering code generator assistant.

# Task
**Title:** Create calculator module
**Description:** Implement calculator.py with add, subtract, multiply, divide and tests

# Implementation Plan
The planner has already analyzed this task and provided the following plan:

## Steps
1. Create calculator.py with basic arithmetic functions
2. Add input validation and error handling
3. Create tests/test_calculator.py with comprehensive tests
4. Add docstrings and type hints
5. Create README with usage examples

# Constraints
- Allowed files: *.py
- Maximum patch size: 50.0 KB per file
- Use best practices and idiomatic code

# Instructions
Generate complete, working code files to implement the plan above.

For each file you create or modify, use this format:

```
# File: path/to/file.py
```python
[complete file content]
```
```

Begin generating code:
"""
```

### Advanced Prompts

Include repository context:

```python
from prompts.executor_prompt import render_executor_prompt_with_context

prompt = render_executor_prompt_with_context(
    session,
    repo_files={
        "calculator.py": "# Existing implementation...",
        "tests/test_calculator.py": "# Existing tests..."
    },
    test_requirements=[
        "All functions must handle division by zero",
        "All functions must validate input types",
        "Test coverage must be above 90%"
    ]
)
```

## Output Schema

The executor stores results in `session.output_json.executor_result`:

```json
{
  "plan_text": "Full plan text from planner...",
  "plan_steps": ["Step 1", "Step 2", ...],
  "executor_result": {
    "patches": [
      {
        "file_path": "calculator.py",
        "content": "def add(a, b):\n    return a + b\n...",
        "action": "create"
      },
      {
        "file_path": "tests/test_calculator.py",
        "content": "import pytest\nfrom calculator import add\n...",
        "action": "create"
      }
    ],
    "applied_count": 2,
    "test_result": {
      "status": "passed",
      "passed": 4,
      "failed": 0,
      "output": "===== test session starts =====\n...",
      "returncode": 0
    },
    "sandbox_path": "/tmp/executor_ws_xyz/session_abc123",
    "timestamp": "2025-01-10T12:35:00.123456"
  }
}
```

## Git Sandbox

The executor creates an isolated git repository for each session:

```bash
# Sandbox structure:
/tmp/executor_ws_xyz789/
└── session_abc123/
    ├── .git/
    ├── calculator.py          # Generated file
    └── tests/
        └── test_calculator.py # Generated test file

# Git history:
$ cd /tmp/executor_ws_xyz789/session_abc123
$ git log --oneline
f8e9a12 Apply 2 patch(es)
a1b2c3d Initial commit

# View changes:
$ git diff HEAD~1
diff --git a/calculator.py b/calculator.py
new file mode 100644
+++ b/calculator.py
+def add(a, b):
+    return a + b
...
```

## Testing End-to-End

Use the provided test script:

```bash
# Start orchestrator
docker-compose up -d

# Run test
python test_executor_flow.py

# Output shows complete flow:
# 1. Create session
# 2. Connect WebSocket
# 3. Approve session (triggers planner)
# 4. Watch planner complete
# 5. Execute session (triggers executor)
# 6. Stream executor events
# 7. Get final result with patches and test results
```

## WebSocket Event Stream

When executor runs, clients receive these events:

```javascript
// Event types:
{type: 'status', status: 'processing', message: 'Starting executor...'}
{type: 'log', message: '[Executor] Implementing: Create calculator module'}
{type: 'log', message: '[Executor] Plan has 5 steps'}
{type: 'log', message: '[Executor] [1/4] Generating code patches...'}
{type: 'log', message: '[Executor] Generated prompt (1850 chars)'}
{type: 'log', message: '[Executor] Calling local model...'}
{type: 'log', message: '[Executor] Generated 2 patch(es)'}
{type: 'log', message: '[Executor] [2/4] Creating git sandbox...'}
{type: 'log', message: '[Executor] Sandbox: /tmp/executor_ws_xyz/session_abc'}
{type: 'log', message: '[Executor] [3/4] Applying patches...'}
{type: 'log', message: '[Executor] Applied 2 patch(es)'}
{type: 'log', message: '[Executor] [4/4] Running tests...'}
{type: 'log', message: '[Executor] Tests: passed'}
{type: 'log', message: '[Executor] Passed: 4, Failed: 0'}
{type: 'log', message: '[Executor] Execution complete!'}
{type: 'status', status: 'completed', message: 'Execution completed'}
```

## Integration with Planner

The executor seamlessly integrates with planner output:

```bash
# Complete workflow:
1. POST /action          → Create session (status: created)
2. POST /session/approve → Trigger planner (status: processing)
3. Planner completes     → Update status (status: completed)
4. POST /session/execute → Trigger executor (status: processing)
5. Executor completes    → Final status (status: completed or failed)
```

## Patch Format

The executor expects LLM responses in this format:

```
# File: calculator.py
```python
def add(a, b):
    """Add two numbers."""
    return a + b

def subtract(a, b):
    """Subtract b from a."""
    return a - b
```

# File: tests/test_calculator.py
```python
import pytest
from calculator import add, subtract

def test_add():
    assert add(2, 3) == 5

def test_subtract():
    assert subtract(5, 3) == 2
```
```

The parser extracts each file and its content into separate patches.

## Error Handling

The executor handles various error scenarios:

**No Plan Steps**:
```json
{
  "error": "No plan_steps found in output_json"
}
```

**Patch Generation Failed**:
```json
{
  "executor_error": "Prompt too large (150 KB)"
}
```

**Test Failures**:
```json
{
  "test_result": {
    "status": "failed",
    "passed": 2,
    "failed": 2,
    "output": "FAILED tests/test_calculator.py::test_divide - ZeroDivisionError"
  }
}
```

**Test Timeout**:
```json
{
  "test_result": {
    "status": "timeout",
    "message": "Tests timed out after 60s"
  }
}
```

## Customization

### Custom Prompt Templates

Edit `prompts/executor_prompt.py` to customize prompts:

```python
def render_executor_prompt(session) -> str:
    # Your custom prompt logic
    return f"""
    Custom code generation prompt for {session.title}

    Use framework X and follow pattern Y...
    """
```

### Custom Patch Parsing

Edit `workers/executor_worker.py`:

```python
def _parse_patches_from_response(self, text: str) -> List[Dict]:
    # Your custom parsing logic
    # Support different file markers, formats, etc.
    pass
```

### Custom Test Execution

Edit `workers/executor_worker.py`:

```python
def _run_tests(self, sandbox_path: str) -> Dict:
    # Run different test framework
    # Custom test discovery
    # Docker-based test execution
    pass
```

### Provider Configuration

Set via environment or CLI:

```bash
# Environment
export MODEL_PROVIDER=anthropic
export ANTHROPIC_API_KEY=sk-ant-...

# CLI
python -m workers.executor_worker --provider anthropic --once
```

## Troubleshooting

### Executor Not Running

**Symptom**: Session stays in "completed" status after /execute, executor doesn't start

**Solutions**:
1. Check orchestrator logs: `docker-compose logs orchestrator`
2. Verify planner completed: Check session has `plan_steps` in `output_json`
3. Run executor manually: `python -m workers.executor_worker --once`

### WebSocket Not Receiving Events

**Symptom**: WebSocket connects but no executor logs appear

**Solutions**:
1. Check WebSocket connection: `wscat -c ws://localhost:8000/ws/session/<ID>/events`
2. Verify session exists: `curl http://localhost:8000/session/<ID>`
3. Check if executor completed before WebSocket connected

### Patch Generation Errors

**Symptom**: Executor fails with "No patches generated"

**Solutions**:
1. Check prompt size: Must be < 100 KB
2. Verify LLM response format matches expected pattern
3. Try different model provider: `--provider openai`
4. Check ModelAdapter logs in executor output

### Git Sandbox Errors

**Symptom**: Executor fails at patch application stage

**Solutions**:
1. Check workspace permissions: `ls -la /tmp/executor_ws_*`
2. Verify git is installed: `which git`
3. Check git config: User email/name must be set
4. Try custom workspace: `--workspace /tmp/my_workspace`

### Test Execution Errors

**Symptom**: Tests fail or timeout

**Solutions**:
1. Check if pytest is installed in sandbox: `pip list | grep pytest`
2. Increase timeout: Edit `_run_tests()` method
3. Check test output in `session.output_json.executor_result.test_result.output`
4. Run tests manually in sandbox: `cd /tmp/executor_ws_*/session_* && pytest`

## Performance Considerations

**Workspace Cleanup**:
```bash
# Sandboxes accumulate in /tmp
# Clean up periodically:
rm -rf /tmp/executor_ws_*
```

**Parallel Execution**:
```python
# Run multiple executor workers for concurrency:
# Terminal 1:
python -m workers.executor_worker --continuous --workspace /tmp/exec1

# Terminal 2:
python -m workers.executor_worker --continuous --workspace /tmp/exec2
```

**Test Timeouts**:
```python
# Adjust timeout for long-running tests:
result = subprocess.run(
    ["pytest", "tests", "-v", "--tb=short"],
    timeout=300  # 5 minutes instead of 60s
)
```

## Next Steps

After executor completes, potential next milestones:

### Milestone 4: Patch Refinement
- If tests fail, trigger executor again with test failure context
- Use `render_patch_refinement_prompt()` for iterative improvement
- Limit refinement attempts (e.g., 3 retries)

### Milestone 5: Human Review
- Add `POST /session/{id}/review` endpoint
- Allow human to approve/reject patches
- Add comments and modification requests
- Re-run executor with feedback

### Milestone 6: Deployment
- Add `POST /session/{id}/deploy` endpoint
- Push patches to actual repository
- Create pull request via GitHub API
- Trigger CI/CD pipeline

## Complete Workflow Example

```bash
# 1. Start services
docker-compose up -d

# 2. Create session
SESSION_ID=$(curl -s -X POST http://localhost:8000/action \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Add user authentication",
    "description": "JWT-based auth with login/signup",
    "model_hint": "local"
  }' | jq -r .session_id)

echo "Created session: $SESSION_ID"

# 3. Connect WebSocket (in another terminal)
wscat -c ws://localhost:8000/ws/session/$SESSION_ID/events

# 4. Approve (triggers planner)
curl -X POST http://localhost:8000/session/$SESSION_ID/approve \
  -H "Content-Type: application/json" \
  -d '{"approved_by":"cli_user"}'

# Wait for planner to complete (watch WebSocket)...

# 5. Execute (triggers executor)
curl -X POST http://localhost:8000/session/$SESSION_ID/execute

# Watch executor stream progress (in WebSocket)...

# 6. Get final result
curl -s http://localhost:8000/session/$SESSION_ID | jq .

# 7. Inspect sandbox
SANDBOX=$(curl -s http://localhost:8000/session/$SESSION_ID | \
  jq -r .output_json.executor_result.sandbox_path)

cd $SANDBOX
git log --oneline
ls -la
cat calculator.py

# 8. Run tests manually
pytest tests -v
```

## API Reference

### POST /session/{id}/execute

Trigger executor for a completed planner session.

**Request**:
```bash
curl -X POST http://localhost:8000/session/{id}/execute
```

**Response (200 OK)**:
```json
{
  "session_id": "abc123",
  "status": "executing",
  "message": "Executor worker started"
}
```

**Errors**:
- 404: Session not found
- 400: Session not in "completed" status
- 400: No plan_steps in output_json

### Session Status Flow

```
created → approved → processing → completed → (execute) → processing → completed/failed
   ↓          ↓          ↓           ↓                        ↓              ↓
POST      POST       Planner     Planner               Executor      Executor
/action   /approve   starts      completes             starts        completes
```

---

**Milestone 3 Complete!** 🎉

The executor worker is fully integrated with the orchestrator. You can now:
- Generate code patches from plans
- Apply patches in git sandboxes
- Run tests automatically
- Stream progress via WebSocket
- Run as integrated background task or standalone CLI worker

Next: Implement Milestone 4 (Patch Refinement) or Milestone 5 (Human Review).
