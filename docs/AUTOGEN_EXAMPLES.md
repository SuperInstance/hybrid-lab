# Autogen PR Workflow - Examples

This document provides practical examples of using the autogen PR workflow for various scenarios.

## Table of Contents

- [Quick Start](#quick-start)
- [Basic Examples](#basic-examples)
- [Advanced Examples](#advanced-examples)
- [Real-World Scenarios](#real-world-scenarios)
- [Troubleshooting](#troubleshooting)

## Quick Start

### First-Time Setup

```bash
# 1. Install GitHub CLI
# macOS
brew install gh

# Linux
sudo apt install gh

# Windows
winget install GitHub.cli

# 2. Authenticate
gh auth login

# 3. Verify setup
python infra/autogen_pr.py --help
```

### Your First Autogen PR

```bash
# Interactive mode (recommended for first time)
python infra/autogen_pr.py --interactive

# Follow the prompts:
# - Description: "my-first-autogen"
# - Title: "Test autogen workflow"
# - Description: "Testing the autogen PR system"
# - Changes: Select "3. Manual"
# - Base branch: (press Enter for default)
# - Draft PR: y
# - Fast tests: y

# When prompted, make a simple change:
echo "# Test file" > test_autogen.txt

# Press Enter to continue
# The script will run tests and create a PR
```

## Basic Examples

### Example 1: Format All Python Files

Apply black formatting to all Python files:

```bash
python infra/autogen_pr.py \
  --description "format-python-files" \
  --title "chore: format all Python files with black" \
  --command "black backend/ agents/ workers/ models/ tests/" \
  --pr-description "Auto-format all Python files using black (line-length=120)"
```

**What happens:**
1. Creates branch `autogen/format-python-files`
2. Runs `black` command
3. Stages formatted files
4. Runs tests to ensure formatting didn't break anything
5. Creates PR with formatting changes

### Example 2: Update Dependencies

Update Python dependencies:

```bash
# First, create a script to update dependencies
cat > /tmp/update_deps.sh << 'EOF'
#!/bin/bash
pip install --upgrade pip
pip-compile requirements.in --upgrade
EOF

chmod +x /tmp/update_deps.sh

# Run autogen
python infra/autogen_pr.py \
  --description "update-dependencies" \
  --title "chore: update Python dependencies" \
  --command "bash /tmp/update_deps.sh" \
  --pr-description "Updated all Python dependencies to latest compatible versions"
```

### Example 3: Add Missing Docstrings

Use a script to add docstrings:

```bash
python infra/autogen_pr.py \
  --description "add-docstrings" \
  --title "docs: add missing docstrings" \
  --command "python scripts/add_docstrings.py" \
  --pr-description "Automatically generated docstrings for functions missing documentation"
```

### Example 4: Apply a Patch File

Apply a patch from a file:

```bash
# Create patch
cat > /tmp/fix.patch << 'EOF'
diff --git a/backend/app/config.py b/backend/app/config.py
index 1234567..abcdefg 100644
--- a/backend/app/config.py
+++ b/backend/app/config.py
@@ -10,7 +10,7 @@ class Settings(BaseSettings):
     MODEL_PROVIDER: str = Field(default="local")
-    ROUTING_ENABLED: bool = Field(default=False)
+    ROUTING_ENABLED: bool = Field(default=True)
EOF

# Apply patch
python infra/autogen_pr.py \
  --description "enable-routing-by-default" \
  --title "config: enable routing by default" \
  --patch-file /tmp/fix.patch \
  --pr-description "Changes ROUTING_ENABLED default from False to True"
```

## Advanced Examples

### Example 5: Generate OpenAPI Schema

Generate and update OpenAPI schema:

```bash
python infra/autogen_pr.py \
  --description "update-openapi-schema" \
  --title "docs: update OpenAPI schema" \
  --command "python -c 'from backend.app.main import app; import json; print(json.dumps(app.openapi(), indent=2))' > docs/openapi.json" \
  --pr-description "Auto-generated OpenAPI schema from FastAPI application"
```

### Example 6: Database Migration

Generate database migration:

```bash
python infra/autogen_pr.py \
  --description "add-user-table-migration" \
  --title "db: add user table migration" \
  --command "alembic revision --autogenerate -m 'add user table'" \
  --pr-description "Auto-generated database migration for user table"
```

### Example 7: Refactor with Multiple Commands

Chain multiple commands:

```bash
cat > /tmp/refactor.sh << 'EOF'
#!/bin/bash
set -e

# 1. Rename files
mv backend/app/old_module.py backend/app/new_module.py

# 2. Update imports
find backend/ -name "*.py" -exec sed -i 's/old_module/new_module/g' {} +

# 3. Run formatter
black backend/

# 4. Sort imports
isort backend/
EOF

chmod +x /tmp/refactor.sh

python infra/autogen_pr.py \
  --description "refactor-module-names" \
  --title "refactor: rename old_module to new_module" \
  --command "bash /tmp/refactor.sh" \
  --pr-description "Refactored module names and updated all imports"
```

### Example 8: Add Type Hints with mypy

Generate type hints using mypy:

```bash
python infra/autogen_pr.py \
  --description "add-type-hints" \
  --title "refactor: add type hints to core modules" \
  --command "python scripts/add_type_hints.py backend/app/" \
  --draft \
  --pr-description "Auto-generated type hints using mypy annotations"
```

## Real-World Scenarios

### Scenario 1: Security Patch from Advisory

You receive a security advisory with a patch:

```bash
# Download patch from security advisory
curl -o /tmp/security.patch https://example.com/advisories/CVE-2024-1234.patch

# Verify patch
cat /tmp/security.patch

# Apply via autogen
python infra/autogen_pr.py \
  --description "security-cve-2024-1234" \
  --title "security: fix CVE-2024-1234" \
  --patch-file /tmp/security.patch \
  --pr-description "Applies security patch for CVE-2024-1234

**Security Advisory**: https://example.com/advisories/CVE-2024-1234

**Impact**: Medium
**CVSS Score**: 6.5

**Description**: Fixes authentication bypass vulnerability in login endpoint.

**Testing**: All tests pass. Manual testing shows login flow works correctly."
```

### Scenario 2: Claude Code Feature Implementation

Using Claude Code to implement a feature:

```bash
# 1. Use Claude Code in your editor to implement the feature
# 2. Review the changes
git diff > /tmp/claude-feature.patch

# 3. Reset to clean state
git checkout .

# 4. Apply via autogen (with human oversight)
python infra/autogen_pr.py \
  --description "add-caching-layer" \
  --title "feat: add Redis caching layer" \
  --patch-file /tmp/claude-feature.patch \
  --pr-description "AI-assisted implementation of Redis caching layer

**Implemented by**: Claude Code
**Review notes**: Please pay special attention to:
- Cache invalidation logic
- Redis connection handling
- Error handling for cache failures

**Testing**:
- Added 15 unit tests for cache operations
- All existing tests pass
- Manual testing shows 40% performance improvement"
```

### Scenario 3: Bulk Configuration Updates

Update configuration across multiple environments:

```bash
cat > /tmp/update_configs.py << 'EOF'
#!/usr/bin/env python3
import json
from pathlib import Path

# Update all config files
configs = Path('infra/configs').glob('*.json')
for config_file in configs:
    with open(config_file) as f:
        config = json.load(f)

    # Update timeout from 30s to 60s
    if 'timeout' in config:
        config['timeout'] = 60

    with open(config_file, 'w') as f:
        json.dump(config, f, indent=2)

print(f"Updated {len(list(configs))} config files")
EOF

python infra/autogen_pr.py \
  --description "increase-timeout" \
  --title "config: increase timeout from 30s to 60s" \
  --command "python /tmp/update_configs.py" \
  --pr-description "Increases timeout across all environment configs from 30s to 60s to reduce timeout errors"
```

### Scenario 4: Generate Test Fixtures

Auto-generate test fixtures:

```bash
python infra/autogen_pr.py \
  --description "generate-test-fixtures" \
  --title "test: generate test fixtures from production data" \
  --command "python scripts/generate_fixtures.py --sample-size 100" \
  --pr-description "Generated test fixtures from sanitized production data

**Data source**: Production DB (sanitized)
**Sample size**: 100 records
**PII removed**: Yes
**Validation**: All tests pass with new fixtures"
```

### Scenario 5: Internationalization (i18n)

Extract and update translation strings:

```bash
cat > /tmp/update_i18n.sh << 'EOF'
#!/bin/bash

# Extract strings
python scripts/extract_i18n.py

# Generate translation files
python scripts/generate_translations.py --languages en,es,fr,de

# Compile translations
python scripts/compile_translations.py
EOF

python infra/autogen_pr.py \
  --description "update-i18n-strings" \
  --title "i18n: update translation strings" \
  --command "bash /tmp/update_i18n.sh" \
  --pr-description "Updated internationalization strings and generated translations for 4 languages"
```

## Troubleshooting

### Issue 1: Tests Fail After Applying Patch

**Symptom**: Tests fail after applying the patch

**Solution**:

```bash
# Branch is preserved, fix the issues
git checkout autogen/your-branch

# Make fixes
# ... edit files ...

# Re-run tests
pytest tests/ -v

# Commit and push
git add .
git commit -m "fix: address test failures"
git push origin autogen/your-branch

# PR automatically updates
```

### Issue 2: No Changes Detected

**Symptom**: "No changes detected. Aborting."

**Solution**:

```bash
# Verify your command actually makes changes
# Run the command manually first:
python your_script.py

# Check for changes
git status

# If changes appear, your command works
# If not, fix your script
```

### Issue 3: Branch Already Exists

**Symptom**: "Branch autogen/fix already exists"

**Solution**:

```bash
# Option 1: Delete and recreate (choose 'y' when prompted)
python infra/autogen_pr.py --description "fix" ...
# Enter 'y' when asked to delete

# Option 2: Use different description
python infra/autogen_pr.py --description "fix-v2" ...

# Option 3: Manually delete branch first
git branch -D autogen/fix
python infra/autogen_pr.py --description "fix" ...
```

### Issue 4: gh CLI Not Authenticated

**Symptom**: "gh CLI is not authenticated"

**Solution**:

```bash
# Authenticate gh CLI
gh auth login

# Follow prompts:
# - Choose GitHub.com
# - Choose HTTPS
# - Authenticate with web browser
# - Follow browser instructions

# Verify
gh auth status
```

### Issue 5: PR Creation Fails

**Symptom**: Error creating pull request

**Solution**:

```bash
# Check if you have push access
gh repo view

# Verify remote is set correctly
git remote -v

# Try creating PR manually
gh pr create --title "Test" --body "Test PR"

# If manual PR works, file an issue with autogen_pr.py logs
```

### Issue 6: Tests Timeout

**Symptom**: Tests take too long and timeout

**Solution**:

```bash
# Use fast mode (stops on first failure)
python infra/autogen_pr.py \
  --description "..." \
  --title "..." \
  --command "..." \
  --fast

# Or skip tests (not recommended)
python infra/autogen_pr.py \
  --description "..." \
  --title "..." \
  --command "..." \
  --skip-tests

# Then run tests manually
pytest tests/ -v
```

## Best Practices

### 1. Small, Focused Changes

✅ **Good**: One clear change per PR

```bash
python infra/autogen_pr.py \
  --description "fix-typo-in-readme" \
  --title "docs: fix typo in README" \
  ...
```

❌ **Bad**: Multiple unrelated changes

```bash
python infra/autogen_pr.py \
  --description "fix-everything" \
  --title "Fix typos, update deps, refactor code, add features" \
  ...
```

### 2. Descriptive Titles and Descriptions

✅ **Good**:

```bash
python infra/autogen_pr.py \
  --description "add-redis-caching" \
  --title "feat: add Redis caching layer for API responses" \
  --pr-description "Implements Redis caching to improve API response times by ~40%"
```

❌ **Bad**:

```bash
python infra/autogen_pr.py \
  --description "stuff" \
  --title "Update code" \
  --pr-description "Made some changes"
```

### 3. Use Draft PRs for Experimental Changes

```bash
python infra/autogen_pr.py \
  --description "experimental-feature" \
  --title "feat: experimental AI-powered search" \
  --draft \
  --pr-description "Experimental implementation - DO NOT MERGE until reviewed"
```

### 4. Test Locally Before Using Autogen

```bash
# Test your changes locally first
python your_script.py
pytest tests/ -v

# If everything works, use autogen
python infra/autogen_pr.py ...
```

### 5. Review AI-Generated Changes Carefully

When using AI tools (Claude Code, GitHub Copilot, etc.):

```bash
# 1. Generate with AI
# 2. Review carefully
# 3. Test manually
# 4. Save as patch
git diff > /tmp/ai-changes.patch
git checkout .

# 5. Apply via autogen
python infra/autogen_pr.py --patch-file /tmp/ai-changes.patch ...

# 6. Request thorough human review
```

## Getting Help

- **Documentation**: [CONTRIBUTING.md](CONTRIBUTING.md)
- **Issues**: Report bugs in autogen_pr.py as GitHub issues
- **Questions**: Use GitHub Discussions

---

**Happy automating!** 🤖
