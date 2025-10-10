from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Hybrid AI Lab API",
    description="Multi-agent workflow orchestration platform",
    version="0.1.0"
)

# Configure CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """Root endpoint."""
    return {"message": "Hybrid AI Lab API"}


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy", "service": "hybrid-ai-lab"}


@app.get("/api/v1/runs")
async def list_runs():
    """List all runs (placeholder)."""
    return {"runs": []}


@app.post("/api/v1/runs")
async def create_run():
    """Create a new run (placeholder)."""
    return {"run_id": "example-run-1", "status": "created"}
