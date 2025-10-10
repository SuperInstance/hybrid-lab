# Frontend Integration

This document shows how to integrate the orchestrator API with your existing React frontend.

## Prerequisites

Your frontend should already have a "Run" UI that can POST tasks. We'll enhance it to:
1. POST to `/action` to create sessions
2. Connect to `/ws/session/{id}/events` via WebSocket to stream updates
3. Display logs and status in real-time

## API Service (services/orchestrator.ts)

Create a new service file to handle orchestrator API calls:

```typescript
// services/orchestrator.ts

const API_BASE_URL = process.env.REACT_APP_ORCHESTRATOR_URL || 'http://localhost:8000';

export interface ActionRequest {
  title: string;
  description?: string;
  model_hint?: string;
  allowed_files?: string[];
  max_patch_size?: number;
}

export interface ActionResponse {
  session_id: string;
  status: string;
  message: string;
}

export interface SessionResponse {
  id: string;
  status: string;
  title: string;
  description?: string;
  model_hint?: string;
  prompt?: string;
  output_json?: any;
  cost_estimate: number;
  approved: boolean;
  created_at: string;
  updated_at: string;
}

export const orchestratorAPI = {
  // Create a new session
  async createAction(request: ActionRequest): Promise<ActionResponse> {
    const response = await fetch(`${API_BASE_URL}/action`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request)
    });

    if (!response.ok) {
      throw new Error(`Failed to create action: ${response.statusText}`);
    }

    return response.json();
  },

  // Get session details
  async getSession(sessionId: string): Promise<SessionResponse> {
    const response = await fetch(`${API_BASE_URL}/session/${sessionId}`);

    if (!response.ok) {
      throw new Error(`Failed to get session: ${response.statusText}`);
    }

    return response.json();
  },

  // Approve session
  async approveSession(sessionId: string, approvedBy: string = 'user'): Promise<any> {
    const response = await fetch(`${API_BASE_URL}/session/${sessionId}/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ approved_by: approvedBy })
    });

    if (!response.ok) {
      throw new Error(`Failed to approve session: ${response.statusText}`);
    }

    return response.json();
  }
};
```

## WebSocket Hook (hooks/useSessionEvents.ts)

Create a React hook to manage WebSocket connections:

```typescript
// hooks/useSessionEvents.ts

import { useState, useEffect, useCallback, useRef } from 'react';

const WS_BASE_URL = process.env.REACT_APP_WS_URL || 'ws://localhost:8000';

export interface SessionEvent {
  type: 'connected' | 'status' | 'log' | 'echo' | 'complete';
  session_id?: string;
  status?: string;
  message?: string;
  timestamp: string;
}

export function useSessionEvents(sessionId: string | null) {
  const [events, setEvents] = useState<SessionEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!sessionId) return;

    const ws = new WebSocket(`${WS_BASE_URL}/ws/session/${sessionId}/events`);
    wsRef.current = ws;

    ws.onopen = () => {
      console.log('WebSocket connected');
      setConnected(true);
      setError(null);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data) as SessionEvent;
        setEvents((prev) => [...prev, data]);
      } catch (err) {
        console.error('Failed to parse WebSocket message:', err);
      }
    };

    ws.onerror = (err) => {
      console.error('WebSocket error:', err);
      setError('WebSocket connection error');
    };

    ws.onclose = () => {
      console.log('WebSocket disconnected');
      setConnected(false);
    };

    return () => {
      ws.close();
    };
  }, [sessionId]);

  const clearEvents = useCallback(() => {
    setEvents([]);
  }, []);

  return { events, connected, error, clearEvents };
}
```

## Enhanced Run UI Component

Update your existing Run UI to integrate with the orchestrator:

```typescript
// components/OrchestratorRun.tsx

import React, { useState } from 'react';
import { orchestratorAPI } from '../services/orchestrator';
import { useSessionEvents } from '../hooks/useSessionEvents';

export function OrchestratorRun() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [modelHint, setModelHint] = useState('local');

  const { events, connected } = useSessionEvents(sessionId);

  const handleStartRun = async () => {
    setLoading(true);

    try {
      const response = await orchestratorAPI.createAction({
        title,
        description,
        model_hint: modelHint
      });

      setSessionId(response.session_id);
      console.log('Session created:', response.session_id);
    } catch (err) {
      console.error('Failed to start run:', err);
      alert('Failed to start run');
    } finally {
      setLoading(false);
    }
  };

  const handleApprove = async () => {
    if (!sessionId) return;

    try {
      await orchestratorAPI.approveSession(sessionId);
      console.log('Session approved');
    } catch (err) {
      console.error('Failed to approve session:', err);
    }
  };

  return (
    <div className="orchestrator-run">
      {!sessionId ? (
        <div className="run-form">
          <h2>Start New Session</h2>

          <div className="form-group">
            <label>Task Title:</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Add authentication feature"
            />
          </div>

          <div className="form-group">
            <label>Description:</label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Detailed task description..."
              rows={4}
            />
          </div>

          <div className="form-group">
            <label>Model:</label>
            <select value={modelHint} onChange={(e) => setModelHint(e.target.value)}>
              <option value="local">Local (Stub)</option>
              <option value="claude">Claude</option>
              <option value="gpt-4">GPT-4</option>
            </select>
          </div>

          <button onClick={handleStartRun} disabled={loading || !title}>
            {loading ? 'Creating...' : 'Start Run'}
          </button>
        </div>
      ) : (
        <div className="session-viewer">
          <div className="session-header">
            <h2>Session: {sessionId}</h2>
            <span className={`status-badge ${connected ? 'connected' : 'disconnected'}`}>
              {connected ? 'Connected' : 'Disconnected'}
            </span>
          </div>

          <div className="logs-container">
            <h3>Session Events</h3>
            <div className="logs">
              {events.map((event, index) => (
                <div key={index} className={`log-entry log-${event.type}`}>
                  <span className="timestamp">{new Date(event.timestamp).toLocaleTimeString()}</span>
                  <span className="type">[{event.type}]</span>
                  <span className="message">{event.message || event.status}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="actions">
            <button onClick={handleApprove}>Approve Session</button>
            <button onClick={() => setSessionId(null)}>Start New</button>
          </div>
        </div>
      )}
    </div>
  );
}
```

## Styling (styles/orchestrator.css)

```css
/* styles/orchestrator.css */

.orchestrator-run {
  padding: 2rem;
  max-width: 900px;
  margin: 0 auto;
}

.run-form {
  background: white;
  padding: 2rem;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}

.form-group {
  margin-bottom: 1.5rem;
}

.form-group label {
  display: block;
  margin-bottom: 0.5rem;
  font-weight: 600;
  color: #555;
}

.form-group input,
.form-group textarea,
.form-group select {
  width: 100%;
  padding: 0.75rem;
  border: 2px solid #ddd;
  border-radius: 4px;
  font-size: 1rem;
}

.session-viewer {
  background: white;
  padding: 2rem;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}

.session-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 1.5rem;
  padding-bottom: 1rem;
  border-bottom: 2px solid #eee;
}

.status-badge {
  padding: 0.25rem 0.75rem;
  border-radius: 12px;
  font-size: 0.875rem;
  font-weight: 600;
}

.status-badge.connected {
  background-color: #d1e7dd;
  color: #0f5132;
}

.status-badge.disconnected {
  background-color: #f8d7da;
  color: #842029;
}

.logs-container {
  margin: 1.5rem 0;
}

.logs {
  background: #1e1e1e;
  padding: 1rem;
  border-radius: 4px;
  max-height: 400px;
  overflow-y: auto;
  font-family: 'Courier New', monospace;
}

.log-entry {
  color: #d4d4d4;
  margin-bottom: 0.5rem;
  font-size: 0.875rem;
}

.log-entry .timestamp {
  color: #888;
  margin-right: 0.5rem;
}

.log-entry .type {
  color: #569cd6;
  margin-right: 0.5rem;
}

.log-entry.log-status {
  color: #4ec9b0;
}

.log-entry.log-log {
  color: #d4d4d4;
}

.log-entry.log-connected {
  color: #6a9955;
}

.actions {
  margin-top: 1.5rem;
  display: flex;
  gap: 1rem;
}

.actions button {
  padding: 0.75rem 1.5rem;
  border: none;
  border-radius: 4px;
  font-weight: 600;
  cursor: pointer;
}

.actions button:first-child {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
}

.actions button:last-child {
  background: #6c757d;
  color: white;
}
```

## Integration Steps

1. **Install dependencies** (if not already installed):
   ```bash
   npm install
   ```

2. **Add environment variables** to `.env`:
   ```
   REACT_APP_ORCHESTRATOR_URL=http://localhost:8000
   REACT_APP_WS_URL=ws://localhost:8000
   ```

3. **Import and use the component** in your app:
   ```typescript
   import { OrchestratorRun } from './components/OrchestratorRun';

   function App() {
     return (
       <div className="App">
         <OrchestratorRun />
       </div>
     );
   }
   ```

4. **Test the integration**:
   - Start the orchestrator backend: `cd backend/orchestrator && ./setup.sh`
   - Start the React frontend: `npm start`
   - Navigate to the orchestrator run page
   - Create a session and watch the WebSocket events stream in real-time

## Testing WebSocket Manually

Use this Node.js script to test WebSocket connection:

```javascript
// test-websocket.js
const WebSocket = require('ws');

const sessionId = 'YOUR_SESSION_ID_HERE';
const ws = new WebSocket(`ws://localhost:8000/ws/session/${sessionId}/events`);

ws.on('open', () => {
  console.log('Connected to session', sessionId);
});

ws.on('message', (data) => {
  const event = JSON.parse(data.toString());
  console.log(`[${event.type}]`, event.message || event.status);
});

ws.on('close', () => {
  console.log('Disconnected');
});
```

Run with: `node test-websocket.js`
