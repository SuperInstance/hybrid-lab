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

## Next Steps

1. **Set up environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # or `venv\Scripts\activate` on Windows
   pip install -r requirements.txt
   ```

2. **Start infrastructure**
   ```bash
   cd infra
   docker-compose up -d
   ```

3. **Run backend**
   ```bash
   cd backend
   uvicorn app.main:app --reload
   ```

4. **Run workers**
   ```bash
   cd workers
   celery -A tasks worker --loglevel=info
   ```

5. **Run frontend**
   ```bash
   cd frontend
   npm install
   npm start
   ```

6. **Run tests**
   ```bash
   pytest tests/
   ```

## Configuration

- Backend API: http://localhost:8000
- Frontend: http://localhost:3000
- Redis: localhost:6379
- API Documentation: http://localhost:8000/docs

## Contributing

See [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) for development guidelines.
