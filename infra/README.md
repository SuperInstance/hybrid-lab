# Infrastructure Scripts

This directory contains infrastructure and automation scripts for the Hybrid Lab project.

## Scripts

### autogen_pr.py

**Purpose**: Automated PR creation tool for AI-assisted code generation and bulk changes.

**Features**:
- Creates branches with `autogen/` prefix
- Applies patches or runs codegen commands
- Runs tests automatically
- Creates PRs with detailed descriptions and checklists
- Requires human approval before merging (via GitHub Actions)

**Requirements**:
- git
- GitHub CLI (`gh`) - [Install](https://cli.github.com/)
- pytest
- Authenticated GitHub CLI (`gh auth login`)

**Quick Start**:

```bash
# Interactive mode (recommended)
python infra/autogen_pr.py --interactive

# Apply a patch
python infra/autogen_pr.py \
  --description "fix-issue" \
  --title "Fix critical issue" \
  --patch-file fixes.patch

# Run code generation
python infra/autogen_pr.py \
  --description "add-schema" \
  --title "Generate OpenAPI schema" \
  --command "python scripts/generate_schema.py"
```

**Documentation**:
- Full usage guide: [docs/CONTRIBUTING.md](../docs/CONTRIBUTING.md#autogen-pr-workflow)
- Examples: [docs/AUTOGEN_EXAMPLES.md](../docs/AUTOGEN_EXAMPLES.md)

**GitHub Action**:
- Workflow: `.github/workflows/autogen-approval.yml`
- Protection: Blocks merges from `autogen/*` branches without human approval
- Labels: Auto-labels PRs with `autogen` and `needs-human-review`

### Dockerfile

Docker configuration for building the Hybrid Lab application image.

### docker-compose.yml

Docker Compose configuration for local development with all services.

### kubernetes/

Kubernetes deployment configurations (if present).

### policies.md

Documentation of model routing policies and budget management strategies.

## Development

### Adding New Infrastructure Scripts

When adding new infrastructure scripts:

1. **Place in `infra/` directory**
2. **Add shebang** (`#!/usr/bin/env python3` or `#!/bin/bash`)
3. **Make executable**: `chmod +x infra/your_script.py`
4. **Add documentation** to this README
5. **Add tests** (if applicable)

### Testing Infrastructure Scripts

```bash
# Test autogen_pr.py help
python infra/autogen_pr.py --help

# Test autogen_pr.py prerequisites check
python infra/autogen_pr.py --interactive
# Ctrl+C after seeing prerequisites check
```

## CI/CD

### GitHub Actions

- **CI Pipeline**: `.github/workflows/ci.yml` - Main CI/CD pipeline
- **Autogen Approval**: `.github/workflows/autogen-approval.yml` - Blocks autogen PRs without approval

### Adding New Workflows

1. Create workflow file in `.github/workflows/`
2. Test locally with `act` (if available)
3. Create PR with workflow changes
4. Verify in GitHub Actions UI

## Deployment

### Docker

Build and run with Docker:

```bash
# Build image
docker build -f infra/Dockerfile -t hybrid-lab:latest .

# Run container
docker run -p 8000:8000 hybrid-lab:latest
```

### Kubernetes

Deploy to Kubernetes:

```bash
# Apply configurations (if present)
kubectl apply -f infra/kubernetes/

# Check deployment
kubectl get pods -l app=hybrid-lab
```

## Monitoring

### Logs

View logs:

```bash
# Docker
docker logs <container-id>

# Kubernetes
kubectl logs -f deployment/hybrid-lab
```

### Metrics

Access metrics:

```bash
# Health check
curl http://localhost:8000/health

# Metrics endpoint (if available)
curl http://localhost:8000/metrics
```

## Troubleshooting

### Common Issues

#### Issue: "gh CLI not authenticated"

**Solution**:
```bash
gh auth login
```

#### Issue: "Not in a git repository"

**Solution**:
```bash
cd /path/to/hybrid-lab
```

#### Issue: "pytest not found"

**Solution**:
```bash
pip install pytest pytest-asyncio pytest-cov
```

## Contributing

See [CONTRIBUTING.md](../docs/CONTRIBUTING.md) for contribution guidelines.

## License

See [LICENSE](../LICENSE) for license information.
