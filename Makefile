.PHONY: help install run-backend run-worker run-frontend test lint clean docker-up docker-down

help:
	@echo "Hybrid AI Lab - Makefile Commands"
	@echo "=================================="
	@echo "install          - Install Python dependencies"
	@echo "run-backend      - Run FastAPI backend in dev mode"
	@echo "run-worker       - Run Celery worker"
	@echo "run-frontend     - Run React frontend"
	@echo "test             - Run all tests"
	@echo "lint             - Run linters (ruff, black)"
	@echo "docker-up        - Start all services with Docker Compose"
	@echo "docker-down      - Stop all Docker services"
	@echo "clean            - Remove Python artifacts and caches"

install:
	pip install -r requirements.txt

run-backend:
	python -m backend.app

run-worker:
	celery -A workers.tasks worker --loglevel=info

run-frontend:
	cd frontend && npm install && npm start

test:
	pytest tests/ -v

lint:
	ruff check backend/ agents/ workers/ tests/
	black --check backend/ agents/ workers/ tests/

format:
	black backend/ agents/ workers/ tests/

docker-up:
	cd infra && docker-compose up -d

docker-down:
	cd infra && docker-compose down

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	rm -rf .coverage htmlcov/
