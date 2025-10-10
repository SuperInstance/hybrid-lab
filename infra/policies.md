# Model Routing Policies

This document describes the intelligent routing policies used in Hybrid Lab to optimize costs while maintaining quality.

## Table of Contents

- [Overview](#overview)
- [Routing Rules](#routing-rules)
- [Task Types](#task-types)
- [Budget Management](#budget-management)
- [Provider Selection](#provider-selection)
- [Cost Optimization Strategies](#cost-optimization-strategies)
- [Configuration](#configuration)
- [Examples](#examples)

## Overview

Hybrid Lab uses **intelligent routing** to send tasks to the most appropriate model provider based on:

1. **Task complexity**: Simple tasks → local, complex tasks → cloud
2. **Cost constraints**: Respect budget limits
3. **Quality requirements**: High-stakes tasks → better models
4. **API availability**: Fall back gracefully if cloud unavailable

### Goals

- ✅ **Minimize costs** by routing simple tasks to local/free providers
- ✅ **Maximize quality** by routing complex tasks to powerful cloud models
- ✅ **Enforce budgets** to prevent cost overruns
- ✅ **Maintain reliability** with graceful fallback

## Routing Rules

### Rule 1: Cheap Tasks → Local Provider

**Tasks:**
- Search and retrieval
- Classification and labeling
- Transcription
- Data extraction
- Validation
- Simple Q&A

**Provider:** Always routed to **local** stub provider (free)

**Rationale:** These tasks are deterministic or simple enough that stubs/local models can handle them without cloud API costs.

### Rule 2: Expensive Tasks → Cloud Provider

**Tasks:**
- Synthesis and summarization
- Content polishing and editing
- Long-form text generation
- Planning and reasoning
- Code generation
- Iterative refinement
- Complex reasoning

**Provider:** Routed to **cloud** provider if available

**Priority:**
1. **Anthropic Claude** (if `ANTHROPIC_API_KEY` set) - Default for quality
2. **OpenAI GPT** (if `OPENAI_API_KEY` set) - Fallback
3. **Local** (if no keys set) - Development fallback

**Rationale:** These tasks benefit significantly from powerful LLMs and justify the cost.

### Rule 3: Unknown Tasks → Default Provider

**Tasks:**
- Tasks with no explicit type
- Custom workflows

**Provider:** Use `MODEL_PROVIDER` environment variable (default: `local`)

**Rationale:** Safe default that doesn't incur costs unexpectedly.

## Task Types

### Cheap Tasks (Local Provider)

#### Search
```python
context = {"task_type": "search", "query": "find documents about AI"}
# Routes to: local provider
# Cost: $0.00
```

#### Classification
```python
context = {"task_type": "classification", "labels": ["positive", "negative"]}
# Routes to: local provider
# Cost: $0.00
```

#### Transcription
```python
context = {"task_type": "transcription", "audio_path": "file.mp3"}
# Routes to: local provider (stub)
# Cost: $0.00
# Note: In production, use real Whisper model locally
```

#### Extraction
```python
context = {"task_type": "extraction", "fields": ["name", "email"]}
# Routes to: local provider
# Cost: $0.00
```

#### Validation
```python
context = {"task_type": "validation", "schema": {...}}
# Routes to: local provider
# Cost: $0.00
```

#### Simple Q&A
```python
context = {"task_type": "simple_qa", "question": "What is 2+2?"}
# Routes to: local provider
# Cost: $0.00
```

### Expensive Tasks (Cloud Provider)

#### Synthesis
```python
context = {"task_type": "synthesis", "sources": ["doc1", "doc2"]}
# Routes to: anthropic (if key set) or openai (fallback)
# Cost: ~$0.01-0.10 depending on length
```

#### Polishing
```python
context = {"task_type": "polishing", "draft": "Rough text..."}
# Routes to: anthropic
# Cost: ~$0.005-0.05
```

#### Long-form Generation
```python
context = {"task_type": "long_form_generation", "topic": "AI ethics"}
# Routes to: anthropic
# Cost: ~$0.05-0.50
```

#### Planning
```python
context = {"task_type": "planning", "task": "Implement auth system"}
# Routes to: anthropic
# Cost: ~$0.02-0.20
```

#### Code Generation
```python
context = {"task_type": "code_generation", "spec": "Create calculator"}
# Routes to: anthropic
# Cost: ~$0.05-0.30
```

#### Refinement
```python
context = {"task_type": "refinement", "iteration": 2}
# Routes to: anthropic
# Cost: ~$0.03-0.25
```

## Budget Management

### Per-Run Budget

Limit spending for a single execution:

```bash
export MODEL_BUDGET=1.0  # Limit to $1.00 per run
```

**Example:**
```python
# Run 1: Planner ($0.05) + Executor ($0.20) + Refinement ($0.15) = $0.40
# Status: ✓ Allowed (under $1.00)

# Run 2: 10 refinement iterations ($0.15 each) = $1.50
# Status: ✗ Blocked after 6 iterations (budget exceeded)
```

### Monthly Budget

Limit total spending per month:

```bash
export MODEL_BUDGET_MONTHLY=50.0  # Limit to $50/month
```

**Tracking:**
- Per-run budget: Reset on each execution
- Monthly budget: Persisted (in production, stored in database)

### Budget Enforcement

When budget is exceeded:

1. **Check before call**: Budget validated before API call
2. **Graceful failure**: Returns error instead of calling API
3. **Budget info**: Error includes current spend and limits
4. **No partial calls**: Either full call succeeds or none

**Example Error:**
```json
{
  "error": "Budget exceeded",
  "details": "Monthly budget exceeded ($50.25 + $0.15 > $50.00)",
  "budget_status": {
    "run_spent": 0.15,
    "run_limit": 1.0,
    "monthly_spent": 50.25,
    "monthly_limit": 50.0
  }
}
```

## Provider Selection

### Decision Flow

```
1. Check FORCE_LOCAL flag
   └─ If true → local provider

2. Check ROUTING_ENABLED flag
   └─ If false → MODEL_PROVIDER env var

3. Infer task type from context
   └─ Search/Classification/etc → Cheap
   └─ Synthesis/Planning/etc → Expensive
   └─ Unknown → Default

4. Apply routing policy
   └─ Cheap tasks → local
   └─ Expensive tasks → check cloud keys
       ├─ ANTHROPIC_API_KEY set → anthropic
       ├─ OPENAI_API_KEY set → openai
       └─ None set → local (fallback)

5. Check budget
   └─ Budget OK → proceed
   └─ Budget exceeded → error

6. Call provider
   └─ Record actual cost
```

### Override Behavior

**Force specific provider:**
```python
# Ignore routing policy, use specific provider
adapter = ModelAdapter(provider="anthropic")
adapter.send("Generate story...", context={...})
# Always uses anthropic regardless of routing
```

**Force all local (testing):**
```bash
export FORCE_LOCAL=true
```

**Disable routing (manual control):**
```bash
export ROUTING_ENABLED=false
export MODEL_PROVIDER=openai  # Use OpenAI for everything
```

## Cost Optimization Strategies

### Strategy 1: Local-First Development

Use local provider during development:

```bash
# Development
export MODEL_PROVIDER=local
export FORCE_LOCAL=true

# All calls free, no API usage
```

Switch to cloud for production:

```bash
# Production
export MODEL_PROVIDER=anthropic
export ANTHROPIC_API_KEY=sk-ant-...
export ROUTING_ENABLED=true
export FORCE_LOCAL=false
```

### Strategy 2: Hybrid Workflows

Combine cheap and expensive operations:

```python
# Cheap: Search for relevant documents
docs = adapter.send("Find documents", context={"task_type": "search"})
# Cost: $0.00 (local)

# Expensive: Synthesize findings
summary = adapter.send("Summarize docs", context={"task_type": "synthesis"})
# Cost: ~$0.05 (anthropic)

# Total: $0.05 instead of $0.10 if both used cloud
```

### Strategy 3: Batch Processing

Group expensive operations:

```python
# Bad: Individual calls
for item in items:
    adapter.send(f"Process {item}", context={"task_type": "polishing"})
# Cost: 10 items × $0.02 = $0.20

# Good: Batch call
adapter.send(f"Process all: {items}", context={"task_type": "polishing"})
# Cost: 1 call × $0.05 = $0.05
```

### Strategy 4: Caching

Cache expensive results:

```python
# First call: Generate plan
plan = adapter.send("Plan auth system", context={"task_type": "planning"})
# Cost: $0.10

# Cache plan, reuse for executor and refinement
# Refinement iterations use cached plan context
# Savings: $0.10 per additional iteration
```

### Strategy 5: Progressive Refinement

Start cheap, refine only if needed:

```python
# 1. Local draft (free)
draft = adapter.send("Draft story", context={"task_type": "simple_qa"})
# Cost: $0.00

# 2. User reviews, requests polish
if needs_polish:
    polished = adapter.send(draft, context={"task_type": "polishing"})
    # Cost: $0.02
# Total: $0.00 or $0.02 vs always $0.10 for cloud generation
```

## Configuration

### Environment Variables

```bash
# Provider Selection
export MODEL_PROVIDER=local           # Default provider: local, openai, anthropic
export ANTHROPIC_API_KEY=sk-ant-...  # Anthropic API key (enables routing to anthropic)
export OPENAI_API_KEY=sk-...          # OpenAI API key (enables routing to openai)

# Budget Limits
export MODEL_BUDGET=1.0               # Per-run budget limit ($1.00)
export MODEL_BUDGET_MONTHLY=50.0      # Monthly budget limit ($50.00)

# Routing Control
export ROUTING_ENABLED=true           # Enable intelligent routing
export FORCE_LOCAL=false              # Force all tasks to local provider

# API Configuration
export API_HOST=0.0.0.0
export API_PORT=8000
```

### Config File (.env)

Create `.env` file in project root:

```bash
# .env
MODEL_PROVIDER=local
ANTHROPIC_API_KEY=sk-ant-your-key-here
MODEL_BUDGET=5.0
MODEL_BUDGET_MONTHLY=100.0
ROUTING_ENABLED=true
FORCE_LOCAL=false
```

### Programmatic Configuration

```python
from backend.app.config import settings, RoutingPolicy, BudgetTracker

# Check current settings
print(f"Provider: {settings.MODEL_PROVIDER}")
print(f"Routing: {settings.ROUTING_ENABLED}")
print(f"Budget: ${settings.MODEL_BUDGET}")

# Get routing policy
policy = RoutingPolicy()
provider = policy.get_provider_for_task(TaskType.SYNTHESIS)
print(f"Synthesis → {provider}")

# Get budget tracker
tracker = BudgetTracker(monthly_limit=50.0, run_limit=1.0)
can_call, reason = tracker.check_budget(estimated_cost=0.15)
print(f"Budget check: {can_call} ({reason})")
```

## Examples

### Example 1: Orchestrator Workflow

Complete workflow with routing:

```python
# 1. Planner (expensive) → anthropic
plan = adapter.send(
    prompt="Create implementation plan",
    context={"task_type": "planning", "title": "Add auth"}
)
# Cost: $0.10
# Provider: anthropic

# 2. Executor (expensive) → anthropic
code = adapter.send(
    prompt="Generate code from plan",
    context={"task_type": "code_generation", "plan_steps": plan}
)
# Cost: $0.25
# Provider: anthropic

# 3. Validation (cheap) → local
valid = adapter.send(
    prompt="Check syntax",
    context={"task_type": "validation", "code": code}
)
# Cost: $0.00
# Provider: local

# Total: $0.35 instead of $0.40 (saves 12%)
```

### Example 2: Writer Team

Multi-agent workflow:

```python
# 1. Research (cheap) → local
facts = adapter.send(
    prompt="Find facts about space",
    context={"task_type": "search", "query": "space exploration"}
)
# Cost: $0.00
# Provider: local

# 2. Writing (expensive) → anthropic
story = adapter.send(
    prompt="Write story using facts",
    context={"task_type": "long_form_generation", "facts": facts}
)
# Cost: $0.15
# Provider: anthropic

# Total: $0.15 instead of $0.20 (saves 25%)
```

### Example 3: Budget-Limited Refinement

Iterative improvement with budget:

```bash
export MODEL_BUDGET=0.50  # Limit to $0.50
```

```python
# Initial generation
result = adapter.send("Create calculator", context={"task_type": "code_generation"})
# Cost: $0.20, Remaining: $0.30

# Refinement iteration 1
result = adapter.send("Fix errors", context={"task_type": "refinement"})
# Cost: $0.15, Remaining: $0.15

# Refinement iteration 2
result = adapter.send("Improve code", context={"task_type": "refinement"})
# Cost: $0.15, Remaining: $0.00

# Refinement iteration 3
result = adapter.send("Add features", context={"task_type": "refinement"})
# ✗ Error: "Run budget exceeded ($0.50 + $0.15 > $0.50)"
# Stops before expensive call
```

### Example 4: Development vs Production

**Development (all local):**
```bash
export FORCE_LOCAL=true
export MODEL_PROVIDER=local

# All calls free
# Fast iteration
# No API usage
```

**Staging (hybrid):**
```bash
export ROUTING_ENABLED=true
export ANTHROPIC_API_KEY=sk-ant-...
export MODEL_BUDGET=10.0

# Smart routing
# Budget limited
# Real API testing
```

**Production (full cloud):**
```bash
export ROUTING_ENABLED=true
export ANTHROPIC_API_KEY=sk-ant-...
export MODEL_BUDGET_MONTHLY=500.0

# Best quality
# Monthly budget
# Full monitoring
```

## Monitoring and Alerts

### Budget Alerts

Set up monitoring for budget usage:

```python
tracker = get_budget_tracker()
budget_info = tracker.get_remaining_budget()

if budget_info["run_remaining"] and budget_info["run_remaining"] < 0.10:
    print("⚠️  Warning: Less than $0.10 remaining in run budget")

if budget_info["monthly_remaining"] and budget_info["monthly_remaining"] < 10.0:
    print("⚠️  Warning: Less than $10 remaining in monthly budget")
```

### Cost Tracking

Log all API calls for analysis:

```python
# After each call
logger.info(f"API call: provider={provider}, task_type={task_type}, cost=${cost:.4f}")
```

### Usage Reports

Generate monthly reports:

```python
# Track by task type
costs_by_type = {
    "planning": 5.25,
    "code_generation": 12.50,
    "refinement": 8.75,
    "search": 0.00,  # All local
}

# Total: $26.50
# Savings from routing: $8.50 (24%)
```

## Best Practices

1. **Always set budgets** in production (`MODEL_BUDGET_MONTHLY`)
2. **Use routing** for cost optimization (`ROUTING_ENABLED=true`)
3. **Test locally** before cloud deployment (`FORCE_LOCAL=true`)
4. **Monitor usage** with logging and alerts
5. **Cache results** to avoid redundant expensive calls
6. **Batch operations** when possible
7. **Progressive refinement** instead of always using best model
8. **Review task types** periodically to optimize routing

## Troubleshooting

### Issue: All tasks using expensive provider

**Solution:** Enable routing
```bash
export ROUTING_ENABLED=true
```

### Issue: Budget exceeded too quickly

**Solution:** Review task types
```python
# Check what's being routed as expensive
policy = RoutingPolicy()
task = policy.infer_task_type(context)
print(f"Task type: {task}")  # Should be cheap for simple tasks
```

### Issue: Quality too low with local provider

**Solution:** Override for critical tasks
```python
# Force cloud for important tasks
adapter = ModelAdapter(provider="anthropic")
```

### Issue: No cloud provider available

**Solution:** Set API key
```bash
export ANTHROPIC_API_KEY=sk-ant-your-key-here
```

---

For implementation details, see `backend/app/config.py` and `backend/app/model_adapter.py`.
