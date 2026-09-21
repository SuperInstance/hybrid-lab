# Hybrid Lab API Documentation

Complete API reference for the Hybrid AI Lab REST API.

**Base URL**: `http://localhost:8000`

**Interactive Documentation**: http://localhost:8000/docs (Swagger UI)

## Table of Contents

- [Overview](#overview)
- [Authentication](#authentication)
- [Endpoints](#endpoints)
  - [Health Check](#health-check)
  - [Create Run](#create-run)
  - [Get Run Status](#get-run-status)
  - [List Runs](#list-runs)
  - [Get Run Result](#get-run-result)
  - [Delete Run](#delete-run)
  - [Stream Run Status](#stream-run-status)
  - [Submit Feedback](#submit-feedback)
  - [Get Statistics](#get-statistics)
- [Data Models](#data-models)
- [Status Codes](#status-codes)
- [Error Handling](#error-handling)
- [Examples](#examples)

## Overview

The Hybrid Lab API provides endpoints for:
- Creating and managing AI agent workflow runs
- Monitoring run status and results
- Providing feedback and requesting revisions
- Viewing statistics and metrics

All endpoints return JSON responses and accept JSON request bodies where applicable.

## Authentication

Currently, the API does not require authentication. This is suitable for local development but should be secured for production deployments.

## Endpoints

### Health Check

Check if the API is running.

**Endpoint**: `GET /health`

**Response**:
```json
{
  "ok": true
}
```

---

### Create Run

Create a new writer team run to research and write about a topic.

**Endpoint**: `POST /api/v1/runs`

**Request Body**:
```json
{
  "topic": "string",
  "num_facts": 3,
  "style": "creative"
}
```

**Parameters**:
- `topic` (required): Topic to research and write about
- `num_facts` (optional): Number of facts to generate (1-10, default: 3)
- `style` (optional): Writing style (default: "creative")

**Response**: `200 OK`
```json
{
  "run_id": "run-abc123def456",
  "status": "pending",
  "message": "Run created successfully. Task ID: celery-task-id"
}
```

**Example**:
```bash
curl -X POST http://localhost:8000/api/v1/runs \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "AI in healthcare",
    "num_facts": 5,
    "style": "informative"
  }'
```

---

### Get Run Status

Get the current status and results of a run.

**Endpoint**: `GET /api/v1/runs/{run_id}`

**Path Parameters**:
- `run_id`: Unique run identifier

**Response**: `200 OK`
```json
{
  "run_id": "run-abc123def456",
  "task_id": "celery-task-id",
  "status": "success",
  "input": {
    "topic": "AI in healthcare",
    "num_facts": 5,
    "style": "informative"
  },
  "result": {
    "draft": "AI is revolutionizing healthcare...",
    "facts": [
      "AI can diagnose diseases faster",
      "Machine learning improves treatment"
    ],
    "logs": ["Researcher started", "Writer completed"]
  },
  "error": null,
  "feedback": [
    {
      "rating": 5,
      "comments": "Excellent work!",
      "timestamp": "2025-01-15T10:30:00.000Z"
    }
  ],
  "revisions": ["run-revision123"],
  "parent_run_id": null,
  "created_at": "2025-01-15T10:00:00.000Z",
  "updated_at": "2025-01-15T10:05:00.000Z",
  "started_at": "2025-01-15T10:00:01.000Z",
  "completed_at": "2025-01-15T10:05:00.000Z"
}
```

**Status Values**:
- `pending`: Run is queued and waiting to start
- `processing`: Run is currently executing
- `success`: Run completed successfully
- `failure`: Run failed with an error

**Example**:
```bash
curl http://localhost:8000/api/v1/runs/run-abc123def456
```

---

### List Runs

List all runs with pagination.

**Endpoint**: `GET /api/v1/runs`

**Query Parameters**:
- `limit` (optional): Maximum number of runs to return (default: 100)
- `offset` (optional): Number of runs to skip (default: 0)

**Response**: `200 OK`
```json
{
  "runs": [
    {
      "run_id": "run-abc123def456",
      "status": "success",
      "created_at": "2025-01-15T10:00:00.000Z",
      ...
    }
  ],
  "count": 1,
  "limit": 100,
  "offset": 0
}
```

**Example**:
```bash
curl http://localhost:8000/api/v1/runs?limit=10&offset=0
```

---

### Get Run Result

Get only the result data from a completed run.

**Endpoint**: `GET /api/v1/runs/{run_id}/result`

**Path Parameters**:
- `run_id`: Unique run identifier

**Response**: `200 OK`
```json
{
  "draft": "AI is revolutionizing healthcare...",
  "facts": [
    "AI can diagnose diseases faster",
    "Machine learning improves treatment"
  ],
  "logs": ["Researcher started", "Writer completed"]
}
```

**Error Responses**:
- `404`: Run not found
- `400`: Run not completed successfully

**Example**:
```bash
curl http://localhost:8000/api/v1/runs/run-abc123def456/result
```

---

### Delete Run

Delete a run and its associated data.

**Endpoint**: `DELETE /api/v1/runs/{run_id}`

**Path Parameters**:
- `run_id`: Unique run identifier

**Response**: `200 OK`
```json
{
  "message": "Run run-abc123def456 deleted successfully"
}
```

**Error Responses**:
- `404`: Run not found

**Example**:
```bash
curl -X DELETE http://localhost:8000/api/v1/runs/run-abc123def456
```

---

### Stream Run Status

Stream real-time status updates via Server-Sent Events (SSE).

**Endpoint**: `GET /api/v1/runs/{run_id}/stream`

**Path Parameters**:
- `run_id`: Unique run identifier

**Response**: Server-Sent Events stream

**Event Types**:
- `status`: Status change event
- `log`: Log message event
- `result`: Final result event (on success)
- `error`: Error event (on failure)
- `complete`: Stream completion event

**Example**:
```javascript
const eventSource = new EventSource(`http://localhost:8000/api/v1/runs/${runId}/stream`);

eventSource.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log('Event:', data);
};

eventSource.addEventListener('error', () => {
  eventSource.close();
});
```

---

### Submit Feedback

Submit feedback on a completed run and optionally request a revision.

**Endpoint**: `POST /api/v1/runs/{run_id}/feedback`

**Path Parameters**:
- `run_id`: Unique run identifier

**Request Body**:
```json
{
  "rating": 4,
  "comments": "Good article but could use more examples",
  "issues": ["Needs more concrete examples"],
  "suggestions": ["Add case studies"],
  "revision_requested": true,
  "revision_instructions": "Please expand with more examples and details"
}
```

**Parameters**:
- `rating` (optional): Rating from 1-5
- `comments` (optional): Textual feedback comments
- `issues` (optional): List of specific issues found
- `suggestions` (optional): List of improvement suggestions
- `revision_requested` (required): Whether to trigger a revision run
- `revision_instructions` (optional): Instructions for the revision

**Response**: `200 OK`
```json
{
  "run_id": "run-abc123def456",
  "message": "Feedback submitted successfully. Revision run created: run-revision123",
  "feedback_added": true,
  "revision_run_id": "run-revision123"
}
```

**Behavior**:
- Feedback is stored in the run's metadata
- If `revision_requested=true`, a new run is created with:
  - Original input modified with revision instructions
  - `parent_run_id` set to the original run
  - Link added to parent's `revisions` list
- Revisions can be submitted for feedback, creating a feedback cycle

**Error Responses**:
- `404`: Run not found
- `400`: Run is not successfully completed (only completed runs can receive feedback)
- `422`: Validation error (e.g., rating out of range)

**Example**:
```bash
curl -X POST http://localhost:8000/api/v1/runs/run-abc123def456/feedback \
  -H "Content-Type: application/json" \
  -d '{
    "rating": 4,
    "comments": "Good overall but needs more detail",
    "revision_requested": true,
    "revision_instructions": "Add more concrete examples and case studies"
  }'
```

**Feedback Workflow**:
1. User submits feedback on completed run
2. Feedback is stored in run metadata
3. If revision requested, new run is created with modified input
4. Revision run executes with original content + feedback context
5. User can provide feedback on revision, creating iterative improvement cycle

---

### Get Statistics

Get run statistics and metrics.

**Endpoint**: `GET /api/v1/stats`

**Response**: `200 OK`
```json
{
  "total_runs": 42,
  "by_status": {
    "pending": 2,
    "processing": 1,
    "success": 35,
    "failure": 4
  }
}
```

**Example**:
```bash
curl http://localhost:8000/api/v1/stats
```

---

## Data Models

### RunInput

```typescript
{
  topic: string;           // Required: Topic to research and write about
  num_facts?: number;      // Optional: Number of facts (1-10, default: 3)
  style?: string;          // Optional: Writing style (default: "creative")
}
```

### RunStatusResponse

```typescript
{
  run_id: string;
  task_id: string;
  status: "pending" | "processing" | "success" | "failure";
  input: object;
  result?: object;
  error?: string;
  feedback?: Array<FeedbackEntry>;
  revisions?: Array<string>;    // List of revision run IDs
  parent_run_id?: string;       // ID of parent run if this is a revision
  created_at: string;           // ISO 8601 timestamp
  updated_at: string;
  started_at?: string;
  completed_at?: string;
}
```

### FeedbackInput

```typescript
{
  rating?: number;                    // 1-5 rating
  comments?: string;                  // Textual feedback
  issues?: Array<string>;             // List of issues
  suggestions?: Array<string>;        // List of suggestions
  revision_requested: boolean;        // Whether to create revision
  revision_instructions?: string;     // Instructions for revision
}
```

### FeedbackEntry

```typescript
{
  rating?: number;
  comments?: string;
  issues?: Array<string>;
  suggestions?: Array<string>;
  revision_requested: boolean;
  revision_instructions?: string;
  timestamp: string;                  // ISO 8601 timestamp
}
```

---

## Status Codes

| Code | Meaning | Description |
|------|---------|-------------|
| 200 | OK | Request succeeded |
| 400 | Bad Request | Invalid request parameters or run state |
| 404 | Not Found | Run not found |
| 422 | Validation Error | Request body validation failed |
| 503 | Service Unavailable | Celery workers not available |

---

## Error Handling

All error responses follow this format:

```json
{
  "detail": "Error message describing what went wrong"
}
```

**Example Error Response**:
```json
{
  "detail": "Run run-abc123 not found"
}
```

**Common Errors**:

1. **Run not found**:
   ```json
   {
     "detail": "Run run-abc123 not found"
   }
   ```

2. **Celery not available**:
   ```json
   {
     "detail": "Celery is not available. Please ensure Redis and Celery workers are running."
   }
   ```

3. **Run not completed**:
   ```json
   {
     "detail": "Can only provide feedback on successfully completed runs. Current status: pending"
   }
   ```

4. **Validation error**:
   ```json
   {
     "detail": [
       {
         "loc": ["body", "rating"],
         "msg": "ensure this value is less than or equal to 5",
         "type": "value_error.number.not_le"
       }
     ]
   }
   ```

---

## Examples

### Complete Workflow: Create Run, Monitor, and Provide Feedback

```bash
# 1. Create a new run
RUN_ID=$(curl -s -X POST http://localhost:8000/api/v1/runs \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "quantum computing",
    "num_facts": 5,
    "style": "technical"
  }' | jq -r '.run_id')

echo "Created run: $RUN_ID"

# 2. Poll for status
while true; do
  STATUS=$(curl -s http://localhost:8000/api/v1/runs/$RUN_ID | jq -r '.status')
  echo "Status: $STATUS"

  if [ "$STATUS" == "success" ] || [ "$STATUS" == "failure" ]; then
    break
  fi

  sleep 2
done

# 3. Get the result
curl http://localhost:8000/api/v1/runs/$RUN_ID/result | jq

# 4. Submit feedback and request revision
REVISION_ID=$(curl -s -X POST http://localhost:8000/api/v1/runs/$RUN_ID/feedback \
  -H "Content-Type: application/json" \
  -d '{
    "rating": 3,
    "comments": "Good start but needs more technical depth",
    "issues": ["Too high-level", "Missing quantum algorithms"],
    "suggestions": ["Add Shor algorithm", "Include error correction"],
    "revision_requested": true,
    "revision_instructions": "Add more technical details about quantum algorithms and error correction"
  }' | jq -r '.revision_run_id')

echo "Revision run created: $REVISION_ID"

# 5. Check parent-child relationship
curl http://localhost:8000/api/v1/runs/$RUN_ID | jq '.revisions'
curl http://localhost:8000/api/v1/runs/$REVISION_ID | jq '.parent_run_id'
```

### Using Server-Sent Events (JavaScript)

```javascript
async function createAndMonitorRun(topic) {
  // Create run
  const response = await fetch('http://localhost:8000/api/v1/runs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      topic: topic,
      num_facts: 5,
      style: 'creative'
    })
  });

  const { run_id } = await response.json();
  console.log('Created run:', run_id);

  // Stream status updates
  const eventSource = new EventSource(
    `http://localhost:8000/api/v1/runs/${run_id}/stream`
  );

  eventSource.onmessage = (event) => {
    const data = JSON.parse(event.data);

    switch (data.type) {
      case 'status':
        console.log('Status:', data.status);
        break;
      case 'log':
        console.log('Log:', data.message);
        break;
      case 'result':
        console.log('Result:', data.data);
        break;
      case 'complete':
        console.log('Run complete!');
        eventSource.close();
        break;
      case 'error':
        console.error('Error:', data.message);
        eventSource.close();
        break;
    }
  };

  eventSource.onerror = (error) => {
    console.error('Stream error:', error);
    eventSource.close();
  };
}
```

### Feedback Iteration Cycle

```bash
# Create initial run
RUN_ID=$(curl -s -X POST http://localhost:8000/api/v1/runs \
  -H "Content-Type: application/json" \
  -d '{"topic": "AI ethics", "num_facts": 3}' | jq -r '.run_id')

# Wait for completion (simplified - use streaming in production)
sleep 10

# First feedback - request revision
REV1=$(curl -s -X POST http://localhost:8000/api/v1/runs/$RUN_ID/feedback \
  -H "Content-Type: application/json" \
  -d '{
    "rating": 3,
    "revision_requested": true,
    "revision_instructions": "Add more diverse perspectives"
  }' | jq -r '.revision_run_id')

# Wait for revision
sleep 10

# Second feedback - request another revision
REV2=$(curl -s -X POST http://localhost:8000/api/v1/runs/$REV1/feedback \
  -H "Content-Type: application/json" \
  -d '{
    "rating": 4,
    "revision_requested": true,
    "revision_instructions": "Add specific case studies"
  }' | jq -r '.revision_run_id')

# Wait and approve final version
sleep 10
curl -s -X POST http://localhost:8000/api/v1/runs/$REV2/feedback \
  -H "Content-Type: application/json" \
  -d '{"rating": 5, "comments": "Perfect!", "revision_requested": false}'

# View the revision chain
echo "Original: $RUN_ID"
echo "Revision 1: $REV1"
echo "Revision 2: $REV2"

curl http://localhost:8000/api/v1/runs/$RUN_ID | jq '{revisions, feedback}'
```

---

## Rate Limiting

Currently, there is no rate limiting implemented. For production deployments, consider adding rate limiting middleware.

## Versioning

The current API version is `v1`, accessible at `/api/v1/*`. Future versions will be introduced as `/api/v2/*` etc., with backward compatibility maintained.

## Support

For issues or questions:
- Check the interactive documentation: http://localhost:8000/docs
- Review the contribution guide: [docs/CONTRIBUTING.md](CONTRIBUTING.md)
- Submit issues via your project's issue tracker

---

*Last updated: 2025-01-15*
