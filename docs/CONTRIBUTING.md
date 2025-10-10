# Contributing to Hybrid Lab

Thank you for your interest in contributing to Hybrid Lab! This document provides guidelines and workflows for contributing to the project.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Workflow](#development-workflow)
- [AI-Assisted Development](#ai-assisted-development)
- [Autogen PR Workflow](#autogen-pr-workflow)
- [Testing](#testing)
- [Code Quality](#code-quality)
- [Pull Request Process](#pull-request-process)
- [Commit Message Guidelines](#commit-message-guidelines)

## Code of Conduct

- Be respectful and inclusive
- Provide constructive feedback
- Focus on collaboration and learning
- Follow project coding standards

## Getting Started

### Prerequisites

- Python 3.10 or higher
- Git
- GitHub CLI (`gh`) - [Install here](https://cli.github.com/)
- Docker (optional, for full testing)

### Initial Setup

1. **Fork and clone the repository:**

```bash
git clone https://github.com/YOUR_USERNAME/hybrid-lab.git
cd hybrid-lab
```

2. **Install dependencies:**

```bash
pip install -r requirements.txt
```

3. **Install pre-commit hooks (optional but recommended):**

```bash
pip install pre-commit
pre-commit install
```

4. **Verify setup:**

```bash
# Run tests
pytest tests/

# Check linting
flake8 backend/ agents/ workers/
black --check backend/ agents/ workers/
```

## Development Workflow

### Standard Workflow (Manual)

1. **Create a feature branch:**

```bash
git checkout -b feature/your-feature-name
```

2. **Make your changes:**

- Write code following project conventions
- Add tests for new functionality
- Update documentation as needed

3. **Run tests locally:**

```bash
pytest tests/ -v
```

4. **Commit your changes:**

```bash
git add .
git commit -m "feat: add new feature"
```

5. **Push and create PR:**

```bash
git push origin feature/your-feature-name
gh pr create --title "Add new feature" --body "Description of changes"
```

### AI-Assisted Workflow (Autogen)

For AI-assisted code generation, refactoring, or applying automated changes, use the **autogen PR workflow**.

## AI-Assisted Development

### When to Use Autogen

Use the autogen workflow for:

- **Code generation**: Generating boilerplate, schemas, or repetitive code
- **Refactoring**: Large-scale refactoring or code improvements
- **Automated fixes**: Applying patches or automated bug fixes
- **Bulk updates**: Updating multiple files with similar changes
- **AI-assisted features**: When using Claude Code or other AI tools

### When NOT to Use Autogen

Don't use autogen for:

- Simple, straightforward changes you can review yourself
- Changes that require deep domain knowledge
- Security-critical modifications
- Direct commits to main/master

## Autogen PR Workflow

### Overview

The autogen PR workflow is a semi-automated process that:

1. Creates a branch with `autogen/` prefix
2. Applies code changes (patches, codegen commands, or manual)
3. Runs tests automatically
4. Creates a PR with detailed description and checklist
5. **Requires human approval** before merging

### Prerequisites

```bash
# Ensure gh CLI is installed and authenticated
gh auth login

# Verify pytest is available
python -m pytest --version
```

### Using the Autogen Script

#### Option 1: Interactive Mode (Recommended for beginners)

```bash
python infra/autogen_pr.py --interactive
```

Follow the prompts to:
- Enter branch description
- Enter PR title and description
- Choose how to apply changes (patch, command, or manual)
- Configure options (draft PR, fast tests, etc.)

#### Option 2: Apply a Patch File

```bash
python infra/autogen_pr.py \
  --description "fix-typing-issues" \
  --title "Fix typing issues in model adapter" \
  --patch-file fixes.patch \
  --pr-description "Fixes type hints and mypy errors"
```

#### Option 3: Run Code Generation Command

```bash
python infra/autogen_pr.py \
  --description "add-openapi-schema" \
  --title "Generate OpenAPI schema" \
  --command "python scripts/generate_openapi.py" \
  --pr-description "Auto-generated OpenAPI schema from FastAPI routes"
```

#### Option 4: Manual Changes

```bash
# Start the workflow, then manually make changes
python infra/autogen_pr.py \
  --description "refactor-config" \
  --title "Refactor configuration module" \
  --interactive
# Select "Manual" when prompted
# Make your changes while the script waits
# Press Enter to continue with tests and PR creation
```

### Autogen Script Options

```bash
python infra/autogen_pr.py --help
```

**Available options:**

- `--description`: Short description for branch name (required)
- `--title`: PR title (required)
- `--pr-description`: Detailed PR description
- `--patch-file`: Path to patch file to apply
- `--command`: Shell command to run for code generation
- `--base-branch`: Base branch (default: main/master)
- `--draft`: Create draft PR
- `--fast`: Run fast tests (stop on first failure)
- `--skip-tests`: Skip tests (NOT recommended)
- `--interactive`: Interactive mode

### What Happens in Autogen Workflow

1. **Prerequisites Check**
   - Verifies git, gh CLI, pytest are installed
   - Checks gh CLI authentication
   - Confirms you're in a git repository

2. **Branch Creation**
   - Creates branch: `autogen/<sanitized-description>`
   - Branches from specified base (default: main/master)
   - Pulls latest changes

3. **Apply Changes**
   - Applies patch file, runs command, or waits for manual changes
   - Validates changes were made

4. **Test Execution**
   - Runs full test suite: `pytest tests/ -v`
   - If tests fail, stops and preserves branch for debugging
   - Only proceeds if all tests pass

5. **Commit & Push**
   - Stages all changes
   - Creates commit with descriptive message
   - Pushes branch to origin

6. **PR Creation**
   - Creates PR using gh CLI
   - Includes auto-generated body with:
     - Description of changes
     - Test results summary
     - Review checklist
     - Human review requirement notice

### Autogen Branch Protection

PRs from `autogen/*` branches are **protected** by GitHub Actions and require:

#### ✅ Required Approvals

- **At least one human reviewer** must approve the PR
- Bot approvals do NOT count
- Approval must be explicit (not just a comment)

#### ✅ Required Checks

All standard CI checks must pass:
- Linting (flake8, black)
- Unit tests (Python 3.10, 3.11)
- Integration tests
- Docker build
- Orchestrator integration

#### 🚫 Merge Protection

The PR **cannot be merged** until:
1. Human approval is submitted
2. All required checks pass
3. `autogen-approval` workflow succeeds

### Reviewing Autogen PRs

If you're reviewing an autogen PR:

#### Review Checklist

- [ ] **Code Quality**
  - Changes follow project conventions
  - Code is readable and well-structured
  - No obvious bugs or errors

- [ ] **Tests**
  - Tests are passing
  - New functionality has adequate test coverage
  - Tests are meaningful (not just placeholders)

- [ ] **Security**
  - No sensitive data exposed (API keys, passwords, etc.)
  - No security vulnerabilities introduced
  - Input validation is present where needed

- [ ] **Documentation**
  - Code is documented (docstrings, comments)
  - README/docs updated if needed
  - Breaking changes are documented

- [ ] **Backwards Compatibility**
  - Changes don't break existing functionality
  - Deprecation warnings added if needed
  - Migration guide provided for breaking changes

- [ ] **Performance**
  - No significant performance regressions
  - Database queries are optimized
  - Resource usage is reasonable

- [ ] **AI-Generated Code**
  - Extra scrutiny for potential hallucinations
  - Verify logic is sound and correct
  - Check for copy-paste errors or inconsistencies

#### How to Approve

1. **Review the code changes thoroughly**

```bash
# Check out the PR locally
gh pr checkout <PR_NUMBER>

# Review changes
git diff main...HEAD

# Run tests locally
pytest tests/ -v
```

2. **Submit an approving review**

```bash
gh pr review <PR_NUMBER> --approve --body "LGTM! Code quality looks good and tests pass."
```

Or use GitHub's web interface:
- Go to the PR
- Click "Files changed"
- Click "Review changes"
- Select "Approve"
- Submit review

3. **Merge once approved**

After approval and all checks pass:

```bash
gh pr merge <PR_NUMBER> --squash
```

### Common Autogen Scenarios

#### Scenario 1: Generating API Schema

```bash
python infra/autogen_pr.py \
  --description "update-openapi-schema" \
  --title "Update OpenAPI schema" \
  --command "python -m backend.app.main --generate-schema > openapi.json"
```

#### Scenario 2: Applying Security Patch

```bash
# First, save the patch to a file
cat > security-patch.patch << 'EOF'
diff --git a/backend/app/auth.py b/backend/app/auth.py
...
EOF

python infra/autogen_pr.py \
  --description "security-patch-cve-2024-1234" \
  --title "Security: Fix CVE-2024-1234" \
  --patch-file security-patch.patch \
  --pr-description "Applies security patch for CVE-2024-1234"
```

#### Scenario 3: Bulk Code Refactoring

```bash
python infra/autogen_pr.py \
  --description "refactor-type-hints" \
  --title "Add type hints to core modules" \
  --command "python scripts/add_type_hints.py" \
  --draft  # Create as draft for review before marking ready
```

#### Scenario 4: AI-Assisted Feature Development

When using Claude Code or other AI tools to generate a feature:

1. **Use AI to generate code** (e.g., Claude Code in your editor)

2. **Save changes to a patch:**

```bash
git diff > /tmp/ai-feature.patch
git checkout .  # Reset changes
```

3. **Use autogen workflow:**

```bash
python infra/autogen_pr.py \
  --description "add-feature-x" \
  --title "Add Feature X" \
  --patch-file /tmp/ai-feature.patch \
  --pr-description "AI-assisted implementation of Feature X"
```

### Troubleshooting Autogen Workflow

#### Tests Fail

If tests fail, the branch is preserved for debugging:

```bash
# Switch to the autogen branch
git checkout autogen/your-description

# Fix the issues
# ... make fixes ...

# Re-run tests
pytest tests/ -v

# Commit fixes
git add .
git commit -m "fix: address test failures"

# Push updates
git push origin autogen/your-description
```

The PR will automatically update with your fixes.

#### Branch Already Exists

If the branch already exists, the script will ask to delete and recreate:

```
⚠ Branch autogen/fix-typing already exists
Delete and recreate? (y/N):
```

Choose `y` to delete and start fresh, or `N` to abort.

#### No Changes Detected

If no changes are made:

```
⚠ No changes detected. Aborting.
```

Verify your patch file or command actually modifies files.

#### GitHub CLI Not Authenticated

```
✗ gh CLI is not authenticated. Run: gh auth login
```

Run `gh auth login` and follow the prompts.

## Testing

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run specific test file
pytest tests/test_model_adapter.py -v

# Run with coverage
pytest tests/ --cov=backend --cov=agents --cov-report=html

# Run fast (stop on first failure)
pytest tests/ -x
```

### Writing Tests

- Place tests in `tests/` directory
- Name test files `test_*.py`
- Name test functions `test_*`
- Use descriptive test names
- Include docstrings explaining what's being tested

Example:

```python
def test_model_adapter_routing_with_budget():
    """Test that model adapter respects budget limits when routing."""
    tracker = BudgetTracker(run_limit=1.0)
    adapter = ModelAdapter(budget_tracker=tracker)

    result = adapter.send("Test", context={"task_type": "synthesis"})

    assert result["cost"] <= 1.0
    assert tracker.run_spent <= 1.0
```

## Code Quality

### Linting

We use `flake8` and `black` for code quality:

```bash
# Check linting
flake8 backend/ agents/ workers/ models/

# Format code
black backend/ agents/ workers/ models/

# Check formatting
black --check backend/ agents/ workers/ models/
```

### Pre-commit Hooks

Install pre-commit hooks to automatically check code before commits:

```bash
pip install pre-commit
pre-commit install

# Run manually
pre-commit run --all-files
```

### Code Style

- **Line length**: 120 characters
- **Imports**: Sorted with isort (black profile)
- **Type hints**: Use type hints for function parameters and returns
- **Docstrings**: Use Google-style docstrings
- **Naming**:
  - Functions/variables: `snake_case`
  - Classes: `PascalCase`
  - Constants: `UPPER_CASE`

## Pull Request Process

### PR Title Format

Use conventional commits format:

```
<type>: <description>

Examples:
feat: add routing policy support
fix: correct budget tracking calculation
docs: update API documentation
refactor: simplify model adapter logic
test: add tests for budget tracking
chore: update dependencies
```

### PR Description

Include:

1. **What** changed
2. **Why** it changed
3. **How** to test it
4. **Breaking changes** (if any)
5. **Related issues** (if any)

Example:

```markdown
## Summary

Adds intelligent routing policy to route cheap tasks to local provider
and expensive tasks to cloud providers.

## Motivation

Reduces API costs by 25-30% for typical workflows while maintaining
quality for complex tasks.

## Changes

- Added `RoutingPolicy` class in `backend/app/config.py`
- Updated `ModelAdapter` to consult routing policy
- Added 50 tests for routing and budget tracking

## Testing

```bash
pytest tests/test_routing_policy.py -v
pytest tests/test_budget_tracking.py -v
```

## Breaking Changes

None. Routing is backwards compatible and optional.

## Related Issues

Closes #123
```

### PR Review Process

1. **Self-review**: Review your own changes before requesting review
2. **Request review**: Tag appropriate reviewers
3. **Address feedback**: Respond to all review comments
4. **Re-request review**: After making changes, re-request review
5. **Merge**: Once approved, squash and merge

## Commit Message Guidelines

### Format

```
<type>(<scope>): <subject>

<body>

<footer>
```

### Types

- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `refactor`: Code refactoring
- `test`: Adding or updating tests
- `chore`: Maintenance tasks
- `perf`: Performance improvements
- `ci`: CI/CD changes

### Examples

```bash
# Simple commit
git commit -m "feat: add routing policy support"

# With scope
git commit -m "fix(adapter): correct cost calculation for gemini"

# With body
git commit -m "feat: add budget tracking

Implements per-run and monthly budget limits to prevent cost overruns.

- Added BudgetTracker class
- Integrated with ModelAdapter
- Added 14 tests for budget scenarios"

# With footer
git commit -m "fix: correct API key validation

Fixes #123"
```

## Getting Help

- **Documentation**: Check [README.md](../README.md) and other docs
- **Issues**: Search existing [GitHub Issues](https://github.com/yourusername/hybrid-lab/issues)
- **Discussions**: Use [GitHub Discussions](https://github.com/yourusername/hybrid-lab/discussions)
- **Stack Overflow**: Tag questions with `hybrid-lab`

## License

By contributing, you agree that your contributions will be licensed under the project's license.

---

**Thank you for contributing to Hybrid Lab!** 🚀
