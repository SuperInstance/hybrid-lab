import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import './App.css';

const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000';

function App() {
  // Form state
  const [topic, setTopic] = useState('');
  const [numFacts, setNumFacts] = useState(3);
  const [style, setStyle] = useState('creative');
  const [modelProvider, setModelProvider] = useState('local');

  // Run state
  const [runId, setRunId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [status, setStatus] = useState('');
  const [logs, setLogs] = useState([]);
  const [draft, setDraft] = useState('');
  const [facts, setFacts] = useState([]);
  const [isComplete, setIsComplete] = useState(false);

  const eventSourceRef = useRef(null);

  // Clean up EventSource on unmount
  useEffect(() => {
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
      }
    };
  }, []);

  const connectToStream = (runId) => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }

    const eventSource = new EventSource(`${API_BASE_URL}/api/v1/runs/${runId}/stream`);
    eventSourceRef.current = eventSource;

    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);

        switch (data.type) {
          case 'status':
            setStatus(data.status);
            break;

          case 'log':
            setLogs((prev) => [...prev, data.message]);
            break;

          case 'result':
            if (data.data) {
              setDraft(data.data.draft || '');
              setFacts(data.data.facts || []);
              if (data.data.logs) {
                setLogs(data.data.logs);
              }
            }
            break;

          case 'complete':
            setIsComplete(true);
            eventSource.close();
            break;

          case 'error':
            setError(data.message || 'Unknown error occurred');
            setIsComplete(true);
            eventSource.close();
            break;

          case 'timeout':
            setError('Stream timeout after 5 minutes');
            setIsComplete(true);
            eventSource.close();
            break;

          default:
            break;
        }
      } catch (err) {
        console.error('Failed to parse SSE message:', err);
      }
    };

    eventSource.onerror = (err) => {
      console.error('EventSource error:', err);
      setError('Lost connection to server');
      eventSource.close();
    };
  };

  const handleStartRun = async () => {
    setLoading(true);
    setError(null);
    setStatus('');
    setLogs([]);
    setDraft('');
    setFacts([]);
    setIsComplete(false);

    try {
      const response = await axios.post(`${API_BASE_URL}/api/v1/runs`, {
        topic,
        num_facts: numFacts,
        style
      });

      const newRunId = response.data.run_id;
      setRunId(newRunId);
      setStatus('pending');

      // Connect to SSE stream
      connectToStream(newRunId);
    } catch (err) {
      if (err.response && err.response.status === 503) {
        setError('Celery is not available. Please ensure Redis and Celery workers are running.');
      } else {
        setError(err.message || 'Failed to start run');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleReset = () => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }
    setRunId(null);
    setStatus('');
    setLogs([]);
    setDraft('');
    setFacts([]);
    setIsComplete(false);
    setError(null);
  };

  return (
    <div className="App">
      <header className="App-header">
        <h1>Hybrid AI Lab</h1>
        <p>Multi-agent workflow orchestration platform</p>
      </header>

      <main className="App-main">
        {!runId ? (
          <div className="run-container">
            <h2>Start a New Writer Team Run</h2>

            <div className="form-group">
              <label htmlFor="topic">Topic:</label>
              <input
                id="topic"
                type="text"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="e.g., space exploration, quantum computing, ocean mysteries"
                className="text-input"
              />
            </div>

            <div className="form-group">
              <label htmlFor="num-facts">Number of Facts (1-10):</label>
              <input
                id="num-facts"
                type="number"
                min="1"
                max="10"
                value={numFacts}
                onChange={(e) => setNumFacts(parseInt(e.target.value))}
                className="number-input"
              />
            </div>

            <div className="form-group">
              <label htmlFor="style">Writing Style:</label>
              <input
                id="style"
                type="text"
                value={style}
                onChange={(e) => setStyle(e.target.value)}
                placeholder="e.g., creative, educational, sci-fi, humorous"
                className="text-input"
              />
            </div>

            <div className="form-group">
              <label htmlFor="model-provider">Model Provider:</label>
              <select
                id="model-provider"
                value={modelProvider}
                onChange={(e) => setModelProvider(e.target.value)}
                className="select-input"
              >
                <option value="local">Local (Stub)</option>
                <option value="openai">OpenAI</option>
                <option value="anthropic">Anthropic (Claude)</option>
                <option value="gemini">Google Gemini</option>
              </select>
              <small className="help-text">
                Set MODEL_PROVIDER environment variable to use in workers
              </small>
            </div>

            <button
              onClick={handleStartRun}
              disabled={loading || !topic.trim()}
              className="start-button"
            >
              {loading ? 'Starting...' : 'Start Run'}
            </button>

            {error && (
              <div className="error-message">
                <strong>Error:</strong> {error}
              </div>
            )}
          </div>
        ) : (
          <div className="run-container">
            <div className="run-header">
              <div>
                <h2>Run: {runId}</h2>
                <p className="status-badge status-{status}">{status}</p>
              </div>
              {isComplete && (
                <button onClick={handleReset} className="reset-button">
                  Start New Run
                </button>
              )}
            </div>

            {error && (
              <div className="error-message">
                <strong>Error:</strong> {error}
              </div>
            )}

            {logs.length > 0 && (
              <div className="logs-section">
                <h3>Logs</h3>
                <div className="logs-container">
                  {logs.map((log, index) => (
                    <div key={index} className="log-entry">
                      {log}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {facts.length > 0 && (
              <div className="facts-section">
                <h3>Facts Gathered</h3>
                <ul className="facts-list">
                  {facts.map((fact, index) => (
                    <li key={index}>{fact}</li>
                  ))}
                </ul>
              </div>
            )}

            {draft && (
              <div className="draft-section">
                <h3>Story Draft</h3>
                <div className="draft-content">
                  {draft}
                </div>
              </div>
            )}

            {!isComplete && !error && (
              <div className="loading-indicator">
                <div className="spinner"></div>
                <p>Waiting for results...</p>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
