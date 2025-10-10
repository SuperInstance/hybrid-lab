# Contributing to Hybrid Lab

Thank you for contributing to Hybrid Lab! This document provides guidelines and setup instructions for local development.

## Table of Contents

- [Development Setup](#development-setup)
- [Code Quality Tools](#code-quality-tools)
- [Running Tests](#running-tests)
- [Pre-commit Hooks](#pre-commit-hooks)
- [CI/CD Pipeline](#cicd-pipeline)
- [Coding Standards](#coding-standards)

## Development Setup

### Prerequisites

- Python 3.10 or 3.11
- Git
- Docker (optional, for orchestrator)
- Redis (optional, for workers)

### Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd hybrid-lab
```

2. Create a virtual environment:
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install --upgrade pip
pip install -r requirements.txt
pip install -e ".[dev]"  # Install with dev dependencies
```

4. Install pre-commit hooks:
```bash
pre-commit install
```

## Code Quality Tools

### Linting with flake8

Check code for style violations:

```bash
# Check all Python files
flake8 backend/ agents/ workers/ models/ tests/

# Check specific file
flake8 backend/app/main.py

# With specific options
flake8 backend/ --max-line-length=120 --max-complexity=15
```

Configuration is in `.flake8` and `pyproject.toml`.

### Formatting with black

Format code automatically:

```bash
# Format all Python files
black backend/ agents/ workers/ models/ tests/

# Check formatting without changing files
black --check backend/ agents/ workers/ models/ tests/

# Format specific file
black backend/app/main.py

# With line length option
black --line-length=120 backend/
```

Configuration is in `pyproject.toml` under `[tool.black]`.

### Import Sorting with isort

Sort imports automatically:

```bash
# Sort imports in all files
isort backend/ agents/ workers/ models/ tests/

# Check imports without changing files
isort --check-only backend/

# Sort specific file
isort backend/app/main.py
```

Configuration is in `pyproject.toml` under `[tool.isort]`.

### Security Scanning with bandit

Check for security issues:

```bash
# Scan all source code
bandit -r backend/ agents/ workers/ models/

# Scan with specific severity level
bandit -r backend/ -ll  # Low severity and above

# Generate report
bandit -r backend/ -f json -o bandit-report.json
```

Configuration is in `pyproject.toml` under `[tool.bandit]`.

## Running Tests

### Unit Tests

```bash
# Run all tests
pytest tests/

# Run with coverage
pytest tests/ --cov=backend --cov=agents --cov=workers --cov=models --cov-report=term-missing

# Run specific test file
pytest tests/test_model_adapter.py

# Run specific test
pytest tests/test_model_adapter.py::test_local_provider

# Run with verbose output
pytest tests/ -v

# Run only fast tests (exclude slow/integration)
pytest tests/ -m "not slow and not integration"
```

### Orchestrator Tests

```bash
cd backend/orchestrator
pytest tests/ -v --cov=app --cov=workers --cov=prompts
```

### Integration Tests

```bash
# Run integration smoke test
python agents/run_writer_team.py --topic "Test" --num-facts 2 --max-rounds 1

# Test model adapter
python -c "from backend.app.model_adapter import ModelAdapter; adapter = ModelAdapter(); print(adapter.send('test'))"

# Test vision tools
python demo_vision_audio.py
```

## Pre-commit Hooks

Pre-commit hooks automatically run code quality checks before each commit.

### Installation

```bash
# Install pre-commit
pip install pre-commit

# Install git hooks
pre-commit install
```

### Usage

```bash
# Hooks run automatically on git commit
git commit -m "Your message"

# Run hooks manually on all files
pre-commit run --all-files

# Run specific hook
pre-commit run black --all-files
pre-commit run flake8 --all-files

# Update hooks to latest versions
pre-commit autoupdate

# Skip hooks (not recommended)
git commit -m "Your message" --no-verify
```

### Hooks Configured

- **trailing-whitespace**: Remove trailing whitespace
- **end-of-file-fixer**: Ensure files end with newline
- **check-yaml**: Validate YAML files
- **check-json**: Validate JSON files
- **check-toml**: Validate TOML files
- **check-added-large-files**: Prevent large files (>1MB)
- **check-merge-conflict**: Detect merge conflict markers
- **detect-private-key**: Prevent committing private keys
- **black**: Format Python code
- **flake8**: Lint Python code
- **isort**: Sort imports
- **pyupgrade**: Upgrade Python syntax to 3.10+
- **bandit**: Security scanning
- **docformatter**: Format docstrings

## CI/CD Pipeline

The CI/CD pipeline runs automatically on push and pull requests to `main`, `master`, and `develop` branches.

### Pipeline Jobs

#### 1. Lint (Fast Fail)

- Runs flake8 for code quality
- Runs black for formatting check
- **Fails on any warnings or errors**

```bash
# Test locally
flake8 backend/ agents/ workers/ models/ tests/ --max-line-length=120
black --check --line-length=120 backend/ agents/ workers/ models/ tests/
```

#### 2. Test (Matrix: Python 3.10, 3.11)

- Installs all dependencies
- Runs unit tests with coverage
- Runs orchestrator tests
- Uploads coverage to Codecov

```bash
# Test locally
pytest tests/ -v --cov=backend --cov=agents --cov=workers --cov=models
cd backend/orchestrator && pytest tests/ -v
```

#### 3. Integration Test

- Runs writer team CLI smoke test
- Tests model adapter
- Tests vision tools
- Tests audio tools

```bash
# Test locally
python agents/run_writer_team.py --topic "Test" --num-facts 2 --max-rounds 1
```

#### 4. Docker Build

- Builds Docker image
- Tests image imports

```bash
# Test locally
cd infra
docker build -f Dockerfile -t hybrid-lab:test ..
docker run --rm hybrid-lab:test python -c "import backend.app.main"
```

#### 5. Orchestrator Integration

- Starts PostgreSQL service
- Tests database connection
- Runs orchestrator API tests with real database

#### 6. Summary

- Reports overall pipeline status
- Fails if any job fails

### Viewing CI Results

- GitHub Actions: Navigate to "Actions" tab in repository
- Pull Requests: Check status at bottom of PR page
- Commits: Green checkmark (✓) or red X (✗) next to commit

## Coding Standards

### Style Guide

- **Line Length**: 120 characters maximum
- **Indentation**: 4 spaces (no tabs)
- **Quotes**: Use double quotes for strings (`"hello"`)
- **Imports**: Sorted with isort, grouped (stdlib, third-party, local)
- **Type Hints**: Use where beneficial, not mandatory
- **Docstrings**: Google style docstrings

### Example

```python
"""Module description."""

import os
import sys
from typing import Dict, Optional

from fastapi import FastAPI
from pydantic import BaseModel

from backend.app.config import settings


class UserModel(BaseModel):
    """User model with validation."""

    username: str
    email: Optional[str] = None


def process_user(user: UserModel) -> Dict[str, str]:
    """
    Process user data.

    Args:
        user: User model instance

    Returns:
        Dictionary with processed data

    Raises:
        ValueError: If user data is invalid
    """
    if not user.username:
        raise ValueError("Username is required")

    return {
        "username": user.username,
        "email": user.email or "unknown",
    }
```

### Commit Message Format

Use conventional commits format:

```
<type>(<scope>): <subject>

<body>

<footer>
```

**Types:**
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation
- `style`: Formatting, missing semicolons, etc.
- `refactor`: Code restructuring
- `test`: Adding tests
- `chore`: Maintenance tasks

**Example:**
```
feat(orchestrator): add refinement worker for iterative code improvement

Implement refinement worker that analyzes test failures and generates
improved patches through LLM calls.

- Add refinement_worker.py with CLI support
- Add POST /session/{id}/refine endpoint
- Support up to 3 refinement iterations
- Add comprehensive test coverage

Closes #123
```

### Pull Request Checklist

Before submitting a PR:

- [ ] All tests pass locally (`pytest tests/`)
- [ ] Code is formatted (`black .` and `isort .`)
- [ ] Code passes linting (`flake8 .`)
- [ ] Pre-commit hooks pass (`pre-commit run --all-files`)
- [ ] New features have tests
- [ ] Documentation is updated
- [ ] Commit messages follow convention
- [ ] PR description explains changes

### Testing Guidelines

1. **Write tests for all new features**
2. **Maintain >80% code coverage**
3. **Use fixtures for common test data**
4. **Mock external services (APIs, databases)**
5. **Test error cases, not just happy paths**
6. **Use descriptive test names**

Example:
```python
def test_model_adapter_handles_missing_provider_gracefully():
    """Test that ModelAdapter raises ValueError for invalid provider."""
    with pytest.raises(ValueError, match="Unknown provider"):
        ModelAdapter(provider="invalid_provider")
```

## Questions or Issues?

- Open an issue on GitHub
- Check existing documentation in `/docs`
- Review example code in `/examples`

## License

This project is licensed under the MIT License - see the LICENSE file for details.
