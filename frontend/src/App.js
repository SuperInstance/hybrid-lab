import React, { useState } from 'react';
import axios from 'axios';
import './App.css';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000';

function App() {
  const [runId, setRunId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [taskDescription, setTaskDescription] = useState('');

  const handleStartRun = async () => {
    setLoading(true);
    setError(null);

    try {
      const response = await axios.post(`${API_BASE_URL}/api/v1/runs`, {
        task: taskDescription,
        config: {}
      });

      setRunId(response.data.run_id);
    } catch (err) {
      setError(err.message || 'Failed to start run');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="App">
      <header className="App-header">
        <h1>Hybrid AI Lab</h1>
        <p>Multi-agent workflow orchestration platform</p>
      </header>

      <main className="App-main">
        <div className="run-container">
          <h2>Start a New Run</h2>

          <div className="form-group">
            <label htmlFor="task-description">Task Description:</label>
            <textarea
              id="task-description"
              value={taskDescription}
              onChange={(e) => setTaskDescription(e.target.value)}
              placeholder="Describe the task for the agent team..."
              rows={5}
              className="task-input"
            />
          </div>

          <button
            onClick={handleStartRun}
            disabled={loading || !taskDescription.trim()}
            className="start-button"
          >
            {loading ? 'Starting...' : 'Start Run'}
          </button>

          {error && (
            <div className="error-message">
              Error: {error}
            </div>
          )}

          {runId && (
            <div className="success-message">
              Run started successfully! ID: <strong>{runId}</strong>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

export default App;
