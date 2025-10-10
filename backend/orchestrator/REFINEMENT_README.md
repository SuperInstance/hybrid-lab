# Refinement Worker - Milestone 4

The refinement worker analyzes test failures from executor output and generates improved code through iterative refinement, automatically fixing bugs and test failures.

## How It Works

1. **Triggered After Executor Failures**: When executor tests fail, you can trigger refinement via `POST /session/{id}/refine`
2. **Failure Analysis**: Parses pytest output to extract specific test failure messages and stack traces
3. **Contextual Refinement**: Uses previous patches and failure details to generate targeted fixes
4. **Iterative Improvement**: Supports up to 3 refinement iterations per session
5. **Git Sandbox**: Creates separate sandboxes for each iteration to track improvements
6. **Test Verification**: Re-runs tests after each refinement to verify fixes
7. **Result Tracking**: Stores all iterations in `session.output_json.refinement_iterations[]`
8. **WebSocket Streaming**: Real-time progress updates for each refinement attempt

## Workflow States

```
Executor fails → POST /refine → Refinement Iteration 1 → Still fails? → POST /refine → Iteration 2 → ...
     ↓                              ↓                          ↓                            ↓
  Test: failed          Test: failed (or passed)     Test: failed (or passed)    Max 3 iterations
```

## Automatic Mode (Integrated)

The refinement runs automatically when you trigger it on a failed executor session:

```bash
# 1. Create session
curl -X POST http://localhost:8000/action \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Division calculator with error handling",
    "description": "Implement divide function with proper error handling",
    "model_hint": "local"
  }'

# 2. Connect WebSocket
wscat -c ws://localhost:8000/ws/session/<SESSION_ID>/events

# 3. Approve (triggers planner)
curl -X POST http://localhost:8000/session/<SESSION_ID>/approve \
  -d '{"approved_by":"user"}'

# Wait for planner...

# 4. Execute (triggers executor)
curl -X POST http://localhost:8000/session/<SESSION_ID>/execute

# If tests fail...

# 5. Refine (triggers refinement iteration 1)
curl -X POST http://localhost:8000/session/<SESSION_ID>/refine

# WebSocket will stream:
# [Refinement] Iteration 1/3
# [Refinement] Analyzing test failures...
# [Refinement] Extracted 2 failure(s)
# [Refinement] [1/4] Generating refined patches...
# [Refinement] Generated prompt (2150 chars)
# [Refinement] Calling local model...
# [Refinement] Generated 2 refined patch(es)
# [Refinement] [2/4] Creating git sandbox...
# [Refinement] Sandbox: /tmp/refine_ws_xyz/session_<ID>_iter1
# [Refinement] [3/4] Applying refined patches...
# [Refinement] Applied 2 refined patch(es)
# [Refinement] [4/4] Running tests...
# [Refinement] Tests: passed
# [Refinement] Passed: 4, Failed: 0
# [Refinement] Refinement successful!
# Status: completed - Refinement succeeded!
```

If tests still fail after iteration 1, repeat:

```bash
# 6. Refine again (iteration 2)
curl -X POST http://localhost:8000/session/<SESSION_ID>/refine

# 7. Refine again (iteration 3 - max)
curl -X POST http://localhost:8000/session/<SESSION_ID>/refine

# After 3 iterations, endpoint returns 400:
# "Session has already been refined 3 times (max: 3)"
```

## Manual Mode (CLI Worker)

You can also run the refinement worker as a standalone CLI worker:

### Single-Shot Mode

Process all failed sessions once and exit:

```bash
cd backend/orchestrator
python -m workers.refinement_worker --once

# Output:
# Refinement Worker initialized:
#   Provider: local
#   Max iterations: 3
#   Workspace: /tmp/refine_ws_xyz
#   Dry run: False
#
# [Refinement Worker] Running in single-shot mode
# Found 2 session(s) needing refinement
#
# [Refinement] Processing session abc123...
#   Title: Division calculator with error handling
#   Current iteration: 0
#   Test failures: 2
#   [1/4] Analyzing test failures...
#   ✓ Extracted 2 failure message(s)
#   [2/4] Generating refined patches...
#   ✓ Generated 2 refined patch(es)
#   [3/4] Creating git sandbox...
#   ✓ Sandbox: /tmp/refine_ws_xyz/session_abc123_iter1
#   [4/4] Running tests...
#   ✓ Tests: passed
#     Passed: 4
#     Failed: 0
#   ✓ Session abc123 refinement successful!
#
# Processed 2 session(s)
```

### Continuous Mode

Run continuously, polling for failed sessions:

```bash
python -m workers.refinement_worker --continuous --poll-interval 10

# Output:
# [Refinement Worker] Running in continuous mode (poll every 10s)
# Press Ctrl+C to stop
#
# [12:30:15] Checking for sessions...
# Found 1 session(s) needing refinement
#
# [Refinement] Processing session def456...
#   ...
```

### CLI Options

```bash
python -m workers.refinement_worker --help

Options:
  --once                Process sessions once and exit
  --continuous         Run continuously (polling mode)
  --poll-interval INT  Polling interval in seconds (default: 5)
  --provider STR       Model provider: local, openai, anthropic (default: local)
  --max-iterations INT Maximum refinement iterations per session (default: 3)
  --dry-run            Don't update database, just simulate
  --workspace PATH     Workspace directory for git sandboxes
```

### Examples

**Dry run (simulation)**:
```bash
python -m workers.refinement_worker --once --dry-run
```

**Use OpenAI with 5 max iterations**:
```bash
export OPENAI_API_KEY=sk-...
python -m workers.refinement_worker --once --provider openai --max-iterations 5
```

**Custom workspace**:
```bash
python -m workers.refinement_worker --once --workspace /tmp/my_refine_workspace
```

**Continuous with 20-second polling**:
```bash
python -m workers.refinement_worker --continuous --poll-interval 20
```

## Refinement Prompt Template

The refinement uses an enhanced prompt template from `prompts/executor_prompt.py`:

```python
from prompts.executor_prompt import render_patch_refinement_prompt

# Generates prompt like:
"""
You are a software engineering debugging assistant.

# Task
**Title:** Division calculator with error handling

# Previous Attempt
Your previous code generation produced the following patches:

## Patch 1: calculator.py
Content length: 523 chars

## Patch 2: tests/test_calculator.py
Content length: 421 chars

# Test Failures

The following tests failed:

1. FAILED tests/test_calculator.py::test_divide_by_zero - AssertionError: Expected ZeroDivisionError
   E   AssertionError: assert None is not None
   E   + where None = divide(10, 0)

2. FAILED tests/test_calculator.py::test_divide_invalid_input - TypeError: unsupported operand type(s)
   E   TypeError: unsupported operand type(s) for /: 'str' and 'int'

# Instructions
Analyze the test failures and generate corrected patches.

Use the same format as before:

```
# File: path/to/file.py
```python
[complete corrected file content]
```
```

Focus on:
1. Fixing the specific issues causing test failures
2. Maintaining backward compatibility
3. Not introducing new bugs
4. Following the original plan

Begin generating corrected code:
"""
```

The prompt includes:
- Original task context
- Previous patches that failed
- Specific test failure messages with stack traces
- Guidance on what to fix

## Output Schema

The refinement stores iterations in `session.output_json.refinement_iterations[]`:

```json
{
  "executor_result": {
    "patches": [...],
    "test_result": {
      "status": "failed",
      "passed": 2,
      "failed": 2,
      "output": "FAILED tests/test_calculator.py::test_divide_by_zero..."
    }
  },
  "refinement_iterations": [
    {
      "iteration": 1,
      "patches": [
        {
          "file_path": "calculator.py",
          "content": "def divide(a, b):\n    if b == 0:\n        raise ZeroDivisionError(...)\n...",
          "action": "create"
        }
      ],
      "test_result": {
        "status": "passed",
        "passed": 4,
        "failed": 0,
        "output": "===== 4 passed in 0.12s =====",
        "returncode": 0
      },
      "sandbox_path": "/tmp/refine_ws_xyz/session_abc123_iter1",
      "previous_failures": [
        "FAILED tests/test_calculator.py::test_divide_by_zero...",
        "FAILED tests/test_calculator.py::test_divide_invalid_input..."
      ],
      "timestamp": "2025-01-10T12:45:00.123456"
    },
    {
      "iteration": 2,
      "patches": [...],
      "test_result": {...},
      ...
    }
  ]
}
```

## Test Failure Extraction

The refinement worker parses pytest output to extract structured failure information:

### Example pytest Output

```
FAILED tests/test_calculator.py::test_divide_by_zero - AssertionError
    def test_divide_by_zero():
>       with pytest.raises(ZeroDivisionError):
E       AssertionError: Expected ZeroDivisionError

    tests/test_calculator.py:12: AssertionError
```

### Extracted Failure

```
FAILED tests/test_calculator.py::test_divide_by_zero - AssertionError
    def test_divide_by_zero():
>       with pytest.raises(ZeroDivisionError):
E       AssertionError: Expected ZeroDivisionError

    tests/test_calculator.py:12: AssertionError
```

This detailed failure information is passed to the LLM for targeted fixes.

## Git Sandbox Per Iteration

Each refinement iteration gets its own git sandbox:

```bash
# Sandbox structure:
/tmp/refine_ws_xyz/
├── session_abc123_iter1/
│   ├── .git/
│   ├── calculator.py          # Refined code (iteration 1)
│   └── tests/
│       └── test_calculator.py # Refined tests (iteration 1)
├── session_abc123_iter2/
│   ├── .git/
│   ├── calculator.py          # Further refined (iteration 2)
│   └── tests/
│       └── test_calculator.py
└── session_abc123_iter3/
    └── ...

# Git history (iteration 1):
$ cd /tmp/refine_ws_xyz/session_abc123_iter1
$ git log --oneline
e7f8a12 Refinement iteration 1: Apply 2 patch(es)
a1b2c3d Initial commit

# View changes:
$ git diff HEAD~1
diff --git a/calculator.py b/calculator.py
new file mode 100644
+++ b/calculator.py
+def divide(a, b):
+    if b == 0:
+        raise ZeroDivisionError("Cannot divide by zero")
+    return a / b
```

Each sandbox preserves the exact state of code at that iteration for debugging.

## Testing End-to-End

Use the provided test script:

```bash
# Start orchestrator
docker-compose up -d

# Run test
python test_refinement_flow.py

# Output shows complete flow:
# 1. Create session with complex requirements
# 2. Approve (planner generates plan)
# 3. Execute (executor generates code, tests fail)
# 4. Refine (iteration 1 analyzes failures and fixes code)
# 5. Check results (show all iterations)
```

## WebSocket Event Stream

When refinement runs, clients receive these events:

```javascript
// Event types:
{type: 'status', status: 'processing', message: 'Starting refinement...'}
{type: 'log', message: '[Refinement] Iteration 1/3'}
{type: 'log', message: '[Refinement] Analyzing test failures...'}
{type: 'log', message: '[Refinement] Extracted 2 failure(s)'}
{type: 'log', message: '[Refinement] [1/4] Generating refined patches...'}
{type: 'log', message: '[Refinement] Generated prompt (2150 chars)'}
{type: 'log', message: '[Refinement] Calling local model...'}
{type: 'log', message: '[Refinement] Generated 2 refined patch(es)'}
{type: 'log', message: '[Refinement] [2/4] Creating git sandbox...'}
{type: 'log', message: '[Refinement] Sandbox: /tmp/refine_ws_xyz/session_abc_iter1'}
{type: 'log', message: '[Refinement] [3/4] Applying refined patches...'}
{type: 'log', message: '[Refinement] Applied 2 refined patch(es)'}
{type: 'log', message: '[Refinement] [4/4] Running tests...'}
{type: 'log', message: '[Refinement] Tests: passed'}
{type: 'log', message: '[Refinement] Passed: 4, Failed: 0'}
{type: 'log', message: '[Refinement] Refinement successful!'}
{type: 'status', status: 'completed', message: 'Refinement succeeded!'}
```

## Integration with Executor

The refinement seamlessly integrates with executor failures:

```bash
# Complete workflow with refinement:
1. POST /action          → Create session (status: created)
2. POST /approve         → Trigger planner (status: processing → completed)
3. POST /execute         → Trigger executor (status: processing → failed)
4. POST /refine          → Trigger refinement iter 1 (status: processing → completed/failed)
5. POST /refine          → Trigger refinement iter 2 (if still failing)
6. POST /refine          → Trigger refinement iter 3 (max iterations)
```

## Error Handling

The refinement handles various error scenarios:

**No Executor Result**:
```json
{
  "detail": "Session has no executor_result - executor may not have run"
}
```

**Tests Did Not Fail**:
```json
{
  "detail": "Test status is 'passed', refinement only works on 'failed' status"
}
```

**Max Iterations Reached**:
```json
{
  "detail": "Session has already been refined 3 times (max: 3)"
}
```

**Refinement Generation Failed**:
```json
{
  "refinement_iterations": [
    {
      "iteration": 1,
      "error": "Prompt too large (150 KB)",
      "timestamp": "2025-01-10T12:45:00.123456"
    }
  ]
}
```

**Tests Still Fail After Refinement**:
```json
{
  "refinement_iterations": [
    {
      "iteration": 1,
      "test_result": {
        "status": "failed",
        "passed": 3,
        "failed": 1,
        "output": "FAILED tests/test_calculator.py::test_edge_case..."
      }
    }
  ]
}
```
Session status remains "failed", can trigger POST /refine again.

## Iteration Limit Strategy

**Why 3 iterations?**
- Most bugs can be fixed in 1-2 iterations
- Prevents infinite refinement loops
- Limits cost accumulation
- Forces re-evaluation after 3 failures

**Configurable via CLI**:
```bash
python -m workers.refinement_worker --max-iterations 5
```

**Configurable via API** (TODO):
```python
# In app/main.py, line 706:
max_iterations = 3  # TODO: Make configurable via settings or request parameter
```

## Customization

### Custom Failure Extraction

Edit `workers/refinement_worker.py` or `app/main.py`:

```python
def _extract_test_failures(test_result: Dict) -> List[str]:
    # Your custom parsing logic
    # Support different test frameworks (unittest, nose, etc.)
    # Extract additional context (line numbers, variables, etc.)
    pass
```

### Custom Refinement Prompts

Edit `prompts/executor_prompt.py`:

```python
def render_patch_refinement_prompt(session, previous_patches, test_failures):
    # Your custom prompt logic
    # Add more context (repo files, documentation, etc.)
    # Use different prompt structure
    return custom_prompt
```

### Auto-Refinement

Automatically trigger refinement after executor failures:

```python
# In app/main.py, run_executor_for_session():
if test_result["status"] == "failed":
    # Store executor result
    crud.update_session_status(db, session_id, SessionStatus.FAILED, ...)

    # Auto-trigger first refinement
    background_tasks.add_task(run_refinement_for_session, session_id, db, 1)
```

### Provider Configuration

Set via environment or CLI:

```bash
# Environment
export MODEL_PROVIDER=anthropic
export ANTHROPIC_API_KEY=sk-ant-...

# CLI
python -m workers.refinement_worker --provider anthropic --once
```

## Troubleshooting

### Refinement Not Triggered

**Symptom**: POST /refine returns 400

**Solutions**:
1. Check session has executor_result: `curl http://localhost:8000/session/<ID> | jq .output_json.executor_result`
2. Verify test status is "failed": `jq .output_json.executor_result.test_result.status`
3. Check iteration count: `jq .output_json.refinement_iterations | length`

### No Test Failures Extracted

**Symptom**: Refinement logs show "Extracted 0 failure(s)"

**Solutions**:
1. Check test output format: `jq .output_json.executor_result.test_result.output`
2. Verify using pytest (not unittest or other framework)
3. Customize `_extract_test_failures()` for your test framework

### Refinement Generates Same Broken Code

**Symptom**: Multiple iterations produce identical or similar failures

**Solutions**:
1. Check prompt includes failure context: Review `render_patch_refinement_prompt()` output
2. Try different model provider: `--provider openai` or `--provider anthropic`
3. Add more context: Use `render_patch_refinement_prompt_with_context()` with repo files
4. Manual intervention: Review failures and adjust task description

### Git Sandbox Errors

**Symptom**: Refinement fails at sandbox creation

**Solutions**:
1. Check workspace permissions: `ls -la /tmp/refine_ws_*`
2. Verify git is installed: `which git`
3. Try custom workspace: `--workspace /tmp/my_refine_workspace`
4. Clean up old sandboxes: `rm -rf /tmp/refine_ws_*`

## Performance Considerations

**Workspace Cleanup**:
```bash
# Sandboxes accumulate in /tmp
# Clean up periodically:
rm -rf /tmp/refine_ws_*
```

**Cost Management**:
```python
# Each refinement iteration costs additional LLM calls
# With 3 iterations max and local stubs:
#   - Iteration 1: ~$0.00 (local stub)
#   - Iteration 2: ~$0.00 (local stub)
#   - Iteration 3: ~$0.00 (local stub)
#
# With OpenAI/Anthropic:
#   - Iteration 1: ~$0.05-0.10
#   - Total for 3 iterations: ~$0.15-0.30
```

**Parallel Refinement**:
```bash
# Run multiple refinement workers:
# Terminal 1:
python -m workers.refinement_worker --continuous --workspace /tmp/refine1

# Terminal 2:
python -m workers.refinement_worker --continuous --workspace /tmp/refine2
```

## Next Steps

After refinement completes or max iterations reached:

### Milestone 5: Human Review
- Add `POST /session/{id}/review` endpoint
- Allow human to review refinement results
- Add comments and approval workflow
- Manually edit code if refinement fails

### Milestone 6: Deployment
- Add `POST /session/{id}/deploy` endpoint
- Push successful refinements to actual repository
- Create pull request with all iteration history
- Trigger CI/CD pipeline

### Advanced Refinement Features
- **Smart iteration limits**: Adjust max_iterations based on test failure count
- **Failure clustering**: Group similar failures for bulk fixes
- **Regression detection**: Ensure new iterations don't break previously passing tests
- **Partial success**: Accept refinements that reduce failures even if not all pass

## Complete Workflow Example

```bash
# 1. Start services
docker-compose up -d

# 2. Create session
SESSION_ID=$(curl -s -X POST http://localhost:8000/action \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Division calculator with validation",
    "description": "Implement divide() with zero check and type validation",
    "model_hint": "local"
  }' | jq -r .session_id)

# 3. Connect WebSocket (another terminal)
wscat -c ws://localhost:8000/ws/session/$SESSION_ID/events

# 4. Approve → Planner
curl -X POST http://localhost:8000/session/$SESSION_ID/approve \
  -d '{"approved_by":"cli"}'

# Wait for planner...

# 5. Execute → Executor (may fail tests)
curl -X POST http://localhost:8000/session/$SESSION_ID/execute

# Wait for executor... Check if tests failed:
curl -s http://localhost:8000/session/$SESSION_ID | \
  jq -r .output_json.executor_result.test_result.status

# If output is "failed":

# 6. Refine iteration 1
curl -X POST http://localhost:8000/session/$SESSION_ID/refine

# Wait for refinement... Check results:
curl -s http://localhost:8000/session/$SESSION_ID | \
  jq .output_json.refinement_iterations[0].test_result.status

# If still "failed", refine iteration 2:
curl -X POST http://localhost:8000/session/$SESSION_ID/refine

# Repeat up to 3 times...

# 7. Get final results
curl -s http://localhost:8000/session/$SESSION_ID | jq .

# 8. Inspect all sandboxes
curl -s http://localhost:8000/session/$SESSION_ID | \
  jq -r '.output_json.refinement_iterations[].sandbox_path' | \
  while read sandbox; do
    echo "=== $sandbox ==="
    cd "$sandbox" && git log --oneline && cat calculator.py
  done
```

## API Reference

### POST /session/{id}/refine

Trigger refinement for a failed executor session.

**Request**:
```bash
curl -X POST http://localhost:8000/session/{id}/refine
```

**Response (200 OK)**:
```json
{
  "session_id": "abc123",
  "status": "refining",
  "iteration": 1,
  "max_iterations": 3,
  "message": "Refinement worker started"
}
```

**Errors**:
- 404: Session not found
- 400: No executor_result (executor not run)
- 400: Test status is not "failed"
- 400: Maximum iterations (3) already reached

### Session Status Flow with Refinement

```
created → approved → processing → completed → execute → processing → failed
   ↓          ↓          ↓           ↓           ↓           ↓          ↓
POST       POST      Planner     Planner      POST      Executor    Tests
/action    /approve  starts      completes    /execute  runs        fail

   → refine → processing → completed/failed
       ↓          ↓              ↓
    POST      Refinement    Tests pass
    /refine   iteration 1   (or still fail)

    → refine → processing → completed/failed
        ↓          ↓              ↓
     POST      Refinement    Iteration 2
     /refine   iteration 2   ...
```

---

**Milestone 4 Complete!** 🎉

The refinement worker provides automatic iterative improvement for failed code. Key features:

- Up to 3 refinement iterations per session
- Intelligent test failure extraction
- Contextual code fixes based on specific failures
- Git sandbox per iteration for full history
- WebSocket streaming for real-time progress
- Both integrated and standalone CLI modes

Next: Implement Milestone 5 (Human Review) or Milestone 6 (Deployment).
