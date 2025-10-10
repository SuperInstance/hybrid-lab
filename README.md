# Hybrid AI Lab

A modular AI lab for orchestrating multi-agent workflows with hybrid compute capabilities.

## Project Purpose

This platform combines AutoGen multi-agent orchestration with distributed task processing (Celery/Redis), a FastAPI backend, and a React frontend to enable complex AI workflows with flexible deployment options.

## Architecture

- **backend/**: FastAPI REST API for managing runs and agents
- **agents/**: AutoGen adapter and agent team configurations
- **workers/**: Celery task workers for distributed processing
- **frontend/**: React web interface for starting and monitoring runs
- **infra/**: Docker and Kubernetes deployment configurations
- **tests/**: Unit and integration tests
- **docs/**: Project documentation
- **models/**: Model configurations and fine-tuning artifacts

## Getting Started

**Important**: All commands should be run from the `hybrid-lab` project root directory.

```bash
cd ~/agent/hybrid-lab  # or wherever you cloned the repo
```

### Quick Start with Makefile

1. **Set up environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # or `venv\Scripts\activate` on Windows
   make install
   ```

2. **Run backend**
   ```bash
   make run-backend
   ```
   Backend will be available at http://localhost:8000

3. **Run workers** (in another terminal)
   ```bash
   make run-worker
   ```

4. **Run frontend** (in another terminal)
   ```bash
   make run-frontend
   ```
   Frontend will be available at http://localhost:3000

5. **Run tests**
   ```bash
   make test
   ```

### Alternative: Manual Commands

- **Backend**: `python -m backend.app`
- **Workers**: `celery -A workers.tasks worker --loglevel=info`
- **Tests**: `pytest tests/ -v`

### Docker Deployment

```bash
make docker-up    # Start all services
make docker-down  # Stop all services
```

## Configuration

- Backend API: http://localhost:8000
- Frontend: http://localhost:3000
- Redis: localhost:6379
- API Documentation: http://localhost:8000/docs

## Contributing

See [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) for development guidelines.
