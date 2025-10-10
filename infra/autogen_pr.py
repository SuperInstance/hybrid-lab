#!/usr/bin/env python3
"""
Automated PR Creation Tool

Creates a branch, applies code changes (patches or runs codegen),
runs tests, and opens a PR if tests pass.

Usage:
    # Apply a patch file
    python infra/autogen_pr.py --description "fix-typing-issues" \\
        --title "Fix typing issues in model adapter" \\
        --patch-file fixes.patch

    # Run a code generation command
    python infra/autogen_pr.py --description "add-openapi-schema" \\
        --title "Generate OpenAPI schema" \\
        --command "python scripts/generate_openapi.py"

    # Interactive mode
    python infra/autogen_pr.py --interactive

Requirements:
    - git repository
    - gh CLI tool installed and authenticated
    - pytest for running tests
"""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple


class Colors:
    """ANSI color codes for terminal output."""
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'


def print_header(msg: str):
    """Print a header message."""
    print(f"\n{Colors.HEADER}{Colors.BOLD}{'=' * 80}{Colors.ENDC}")
    print(f"{Colors.HEADER}{Colors.BOLD}{msg}{Colors.ENDC}")
    print(f"{Colors.HEADER}{Colors.BOLD}{'=' * 80}{Colors.ENDC}\n")


def print_success(msg: str):
    """Print a success message."""
    print(f"{Colors.OKGREEN}✓ {msg}{Colors.ENDC}")


def print_error(msg: str):
    """Print an error message."""
    print(f"{Colors.FAIL}✗ {msg}{Colors.ENDC}")


def print_warning(msg: str):
    """Print a warning message."""
    print(f"{Colors.WARNING}⚠ {msg}{Colors.ENDC}")


def print_info(msg: str):
    """Print an info message."""
    print(f"{Colors.OKCYAN}ℹ {msg}{Colors.ENDC}")


def run_command(cmd: str, check: bool = True, capture_output: bool = False) -> Tuple[int, str, str]:
    """
    Run a shell command.

    Args:
        cmd: Command to run
        check: If True, raise exception on non-zero exit
        capture_output: If True, capture and return stdout/stderr

    Returns:
        Tuple of (return_code, stdout, stderr)
    """
    print_info(f"Running: {cmd}")

    if capture_output:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True
        )
        if check and result.returncode != 0:
            print_error(f"Command failed with exit code {result.returncode}")
            print(f"STDOUT: {result.stdout}")
            print(f"STDERR: {result.stderr}")
            raise subprocess.CalledProcessError(result.returncode, cmd)
        return result.returncode, result.stdout, result.stderr
    else:
        result = subprocess.run(cmd, shell=True)
        if check and result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, cmd)
        return result.returncode, "", ""


def check_prerequisites():
    """Check that required tools are installed."""
    print_header("Checking Prerequisites")

    # Check git
    try:
        run_command("git --version", capture_output=True)
        print_success("git is installed")
    except subprocess.CalledProcessError:
        print_error("git is not installed")
        sys.exit(1)

    # Check gh CLI
    try:
        run_command("gh --version", capture_output=True)
        print_success("gh CLI is installed")
    except subprocess.CalledProcessError:
        print_error("gh CLI is not installed. Install from: https://cli.github.com/")
        sys.exit(1)

    # Check gh auth status
    try:
        returncode, stdout, _ = run_command("gh auth status", check=False, capture_output=True)
        if returncode == 0:
            print_success("gh CLI is authenticated")
        else:
            print_error("gh CLI is not authenticated. Run: gh auth login")
            sys.exit(1)
    except subprocess.CalledProcessError:
        print_error("gh CLI authentication check failed")
        sys.exit(1)

    # Check we're in a git repo
    try:
        run_command("git rev-parse --git-dir", capture_output=True)
        print_success("Current directory is a git repository")
    except subprocess.CalledProcessError:
        print_error("Not in a git repository")
        sys.exit(1)

    # Check pytest is available
    try:
        run_command("python -m pytest --version", capture_output=True)
        print_success("pytest is installed")
    except subprocess.CalledProcessError:
        print_warning("pytest not found - tests may fail")


def get_current_branch() -> str:
    """Get the current git branch name."""
    _, stdout, _ = run_command("git branch --show-current", capture_output=True)
    return stdout.strip()


def get_default_branch() -> str:
    """Get the default branch (main or master)."""
    try:
        # Try to get default branch from remote
        _, stdout, _ = run_command(
            "git symbolic-ref refs/remotes/origin/HEAD --short",
            check=False,
            capture_output=True
        )
        if stdout.strip():
            # Remove 'origin/' prefix
            return stdout.strip().replace('origin/', '')
    except:
        pass

    # Fallback: check which exists locally
    _, stdout, _ = run_command("git branch", capture_output=True)
    branches = [b.strip().replace('* ', '') for b in stdout.split('\n')]

    if 'main' in branches:
        return 'main'
    elif 'master' in branches:
        return 'master'
    else:
        return 'main'  # Default fallback


def sanitize_branch_name(description: str) -> str:
    """Sanitize description for use in branch name."""
    # Convert to lowercase, replace spaces and special chars with hyphens
    sanitized = re.sub(r'[^a-z0-9-]', '-', description.lower())
    # Remove multiple consecutive hyphens
    sanitized = re.sub(r'-+', '-', sanitized)
    # Remove leading/trailing hyphens
    sanitized = sanitized.strip('-')
    # Limit length
    return sanitized[:50]


def create_branch(description: str, base_branch: Optional[str] = None) -> str:
    """
    Create a new autogen branch.

    Args:
        description: Short description for branch name
        base_branch: Base branch to branch from (default: main/master)

    Returns:
        Full branch name (autogen/<sanitized-description>)
    """
    print_header("Creating Branch")

    if not base_branch:
        base_branch = get_default_branch()

    print_info(f"Base branch: {base_branch}")

    # Ensure we're on base branch and up to date
    current_branch = get_current_branch()
    if current_branch != base_branch:
        print_info(f"Switching from {current_branch} to {base_branch}")
        run_command(f"git checkout {base_branch}")

    # Pull latest changes
    print_info("Pulling latest changes")
    run_command(f"git pull origin {base_branch}")

    # Create branch name
    sanitized = sanitize_branch_name(description)
    branch_name = f"autogen/{sanitized}"

    # Check if branch already exists
    _, stdout, _ = run_command("git branch --list", capture_output=True)
    if branch_name in stdout:
        print_warning(f"Branch {branch_name} already exists")
        response = input("Delete and recreate? (y/N): ")
        if response.lower() == 'y':
            run_command(f"git branch -D {branch_name}")
        else:
            print_error("Branch already exists. Aborting.")
            sys.exit(1)

    # Create and checkout new branch
    run_command(f"git checkout -b {branch_name}")
    print_success(f"Created branch: {branch_name}")

    return branch_name


def apply_patch(patch_file: str) -> bool:
    """
    Apply a patch file.

    Args:
        patch_file: Path to patch file

    Returns:
        True if successful, False otherwise
    """
    print_header("Applying Patch")

    if not os.path.exists(patch_file):
        print_error(f"Patch file not found: {patch_file}")
        return False

    try:
        run_command(f"git apply --check {patch_file}")
        run_command(f"git apply {patch_file}")
        print_success(f"Applied patch: {patch_file}")
        return True
    except subprocess.CalledProcessError:
        print_error(f"Failed to apply patch: {patch_file}")
        return False


def run_codegen_command(command: str) -> bool:
    """
    Run a code generation command.

    Args:
        command: Shell command to run

    Returns:
        True if successful, False otherwise
    """
    print_header("Running Code Generation")

    try:
        run_command(command)
        print_success(f"Command executed successfully")
        return True
    except subprocess.CalledProcessError:
        print_error(f"Command failed: {command}")
        return False


def check_for_changes() -> bool:
    """Check if there are any changes to commit."""
    _, stdout, _ = run_command("git status --porcelain", capture_output=True)
    return bool(stdout.strip())


def stage_changes():
    """Stage all changes."""
    print_header("Staging Changes")

    if not check_for_changes():
        print_warning("No changes to stage")
        return

    # Show what will be staged
    run_command("git status")

    # Stage all changes
    run_command("git add -A")
    print_success("Staged all changes")


def run_tests(test_path: str = "tests/", fast: bool = False) -> Tuple[bool, str]:
    """
    Run the test suite.

    Args:
        test_path: Path to tests
        fast: If True, run faster subset of tests

    Returns:
        Tuple of (success: bool, output: str)
    """
    print_header("Running Tests")

    # Build test command
    cmd = f"python -m pytest {test_path} -v"

    if fast:
        cmd += " -x"  # Stop on first failure
        print_info("Running in fast mode (stop on first failure)")

    try:
        returncode, stdout, stderr = run_command(cmd, check=False, capture_output=True)

        # Print output
        print(stdout)
        if stderr:
            print(stderr)

        if returncode == 0:
            print_success("All tests passed!")
            return True, stdout
        else:
            print_error("Tests failed")
            return False, stdout + "\n" + stderr
    except Exception as e:
        print_error(f"Failed to run tests: {e}")
        return False, str(e)


def commit_changes(message: str):
    """Commit staged changes."""
    print_header("Committing Changes")

    if not check_for_changes():
        print_warning("No changes to commit")
        return

    # Create commit message
    commit_msg = f"""{message}

This commit was generated automatically by the autogen PR tool.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

Co-Authored-By: Claude <noreply@anthropic.com>
"""

    # Write commit message to temp file
    with open("/tmp/autogen_commit_msg.txt", "w") as f:
        f.write(commit_msg)

    run_command("git commit -F /tmp/autogen_commit_msg.txt")
    print_success("Changes committed")


def push_branch(branch_name: str):
    """Push branch to remote."""
    print_header("Pushing Branch")

    run_command(f"git push -u origin {branch_name}")
    print_success(f"Pushed branch to origin: {branch_name}")


def create_pr_body(title: str, description: str, test_output: str, changes_summary: str) -> str:
    """
    Create PR body with description and checklist.

    Args:
        title: PR title
        description: Description of changes
        test_output: Test output summary
        changes_summary: Summary of changed files

    Returns:
        Formatted PR body
    """
    # Extract test summary from output
    test_summary = "Tests passed"
    if "passed" in test_output:
        # Try to extract "X passed" from pytest output
        match = re.search(r'(\d+ passed[^=]*)', test_output)
        if match:
            test_summary = match.group(1).strip()

    body = f"""## 🤖 Automated PR

{description}

### Changes Made

{changes_summary}

### Test Results

```
{test_summary}
```

### Review Checklist

- [ ] Code changes are correct and follow project conventions
- [ ] Tests are comprehensive and passing
- [ ] Documentation is updated (if needed)
- [ ] No sensitive data or credentials exposed
- [ ] Changes are backwards compatible (or breaking changes documented)
- [ ] Performance impact is acceptable
- [ ] Security implications reviewed

### Human Review Required

⚠️ **This PR was generated automatically and requires human approval before merging.**

This branch is protected by the `autogen-approval` GitHub Action, which blocks merges
from `autogen/*` branches until a human reviewer approves.

### Generated By

- Tool: `infra/autogen_pr.py`
- Date: {datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC")}
- Base Branch: Automatically determined

---

🤖 Generated with [Claude Code](https://claude.com/claude-code)
"""

    return body


def get_changes_summary() -> str:
    """Get a summary of changed files."""
    _, stdout, _ = run_command("git diff --cached --stat", capture_output=True)
    return stdout.strip() if stdout.strip() else "No changes"


def create_pull_request(
    branch_name: str,
    title: str,
    description: str,
    test_output: str,
    base_branch: str,
    draft: bool = False
) -> str:
    """
    Create a pull request using gh CLI.

    Args:
        branch_name: Branch to create PR from
        title: PR title
        description: PR description
        test_output: Test results
        base_branch: Base branch to merge into
        draft: If True, create draft PR

    Returns:
        PR URL
    """
    print_header("Creating Pull Request")

    # Get changes summary
    changes_summary = get_changes_summary()

    # Create PR body
    body = create_pr_body(title, description, test_output, changes_summary)

    # Write body to temp file
    body_file = "/tmp/autogen_pr_body.md"
    with open(body_file, "w") as f:
        f.write(body)

    # Create PR command
    cmd = f'gh pr create --title "{title}" --body-file {body_file} --base {base_branch}'

    if draft:
        cmd += " --draft"
        print_info("Creating draft PR")

    # Create PR
    _, stdout, _ = run_command(cmd, capture_output=True)
    pr_url = stdout.strip()

    print_success(f"Pull request created: {pr_url}")
    return pr_url


def interactive_mode() -> dict:
    """Run in interactive mode to gather inputs."""
    print_header("Interactive Mode")

    config = {}

    # Get description
    print("\n" + Colors.BOLD + "Enter a short description (for branch name):" + Colors.ENDC)
    print("  Example: fix-typing-issues, add-openapi-schema")
    config['description'] = input("> ").strip()

    # Get title
    print("\n" + Colors.BOLD + "Enter PR title:" + Colors.ENDC)
    print("  Example: Fix typing issues in model adapter")
    config['title'] = input("> ").strip()

    # Get full description
    print("\n" + Colors.BOLD + "Enter PR description (press Enter twice to finish):" + Colors.ENDC)
    lines = []
    while True:
        line = input()
        if line == "" and (not lines or lines[-1] == ""):
            break
        lines.append(line)
    config['pr_description'] = "\n".join(lines).strip()

    # Get change method
    print("\n" + Colors.BOLD + "How should changes be applied?" + Colors.ENDC)
    print("  1. Apply patch file")
    print("  2. Run command")
    print("  3. Manual (I'll make changes myself)")
    choice = input("> ").strip()

    if choice == "1":
        print("\n" + Colors.BOLD + "Enter path to patch file:" + Colors.ENDC)
        config['patch_file'] = input("> ").strip()
    elif choice == "2":
        print("\n" + Colors.BOLD + "Enter command to run:" + Colors.ENDC)
        config['command'] = input("> ").strip()
    else:
        config['manual'] = True

    # Get base branch
    default_base = get_default_branch()
    print(f"\n{Colors.BOLD}Enter base branch (default: {default_base}):{Colors.ENDC}")
    base = input("> ").strip()
    config['base_branch'] = base if base else default_base

    # Draft PR?
    print("\n" + Colors.BOLD + "Create as draft PR? (y/N):" + Colors.ENDC)
    config['draft'] = input("> ").strip().lower() == 'y'

    # Fast tests?
    print("\n" + Colors.BOLD + "Run fast tests (stop on first failure)? (y/N):" + Colors.ENDC)
    config['fast_tests'] = input("> ").strip().lower() == 'y'

    return config


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Automated PR creation tool for AI-assisted code generation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Apply a patch file
  %(prog)s --description "fix-typing" --title "Fix typing issues" --patch-file fixes.patch

  # Run a codegen command
  %(prog)s --description "add-schema" --title "Generate OpenAPI schema" --command "python scripts/gen.py"

  # Interactive mode
  %(prog)s --interactive
        """
    )

    parser.add_argument(
        "--description",
        help="Short description for branch name (e.g., 'fix-typing-issues')"
    )
    parser.add_argument(
        "--title",
        help="PR title"
    )
    parser.add_argument(
        "--pr-description",
        help="Detailed PR description"
    )
    parser.add_argument(
        "--patch-file",
        help="Path to patch file to apply"
    )
    parser.add_argument(
        "--command",
        help="Command to run for code generation"
    )
    parser.add_argument(
        "--base-branch",
        help="Base branch to merge into (default: main/master)"
    )
    parser.add_argument(
        "--draft",
        action="store_true",
        help="Create draft PR"
    )
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Run fast tests (stop on first failure)"
    )
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="Skip running tests (not recommended)"
    )
    parser.add_argument(
        "--interactive", "-i",
        action="store_true",
        help="Run in interactive mode"
    )

    args = parser.parse_args()

    # Check prerequisites
    check_prerequisites()

    # Interactive mode
    if args.interactive:
        config = interactive_mode()
        args.description = config['description']
        args.title = config['title']
        args.pr_description = config.get('pr_description', '')
        args.patch_file = config.get('patch_file')
        args.command = config.get('command')
        args.base_branch = config['base_branch']
        args.draft = config['draft']
        args.fast = config['fast_tests']
        manual = config.get('manual', False)
    else:
        manual = False

        # Validate required args
        if not args.description:
            print_error("--description is required (or use --interactive)")
            sys.exit(1)
        if not args.title:
            print_error("--title is required (or use --interactive)")
            sys.exit(1)

    # Create branch
    branch_name = create_branch(args.description, args.base_branch)

    try:
        # Apply changes
        if args.patch_file:
            success = apply_patch(args.patch_file)
            if not success:
                print_error("Failed to apply patch. Aborting.")
                run_command(f"git checkout {args.base_branch or get_default_branch()}")
                run_command(f"git branch -D {branch_name}")
                sys.exit(1)
        elif args.command:
            success = run_codegen_command(args.command)
            if not success:
                print_error("Code generation failed. Aborting.")
                run_command(f"git checkout {args.base_branch or get_default_branch()}")
                run_command(f"git branch -D {branch_name}")
                sys.exit(1)
        elif manual:
            print_info("Manual mode: Make your changes now, then press Enter to continue")
            input()
        else:
            print_error("No changes specified (--patch-file, --command, or --interactive with manual)")
            run_command(f"git checkout {args.base_branch or get_default_branch()}")
            run_command(f"git branch -D {branch_name}")
            sys.exit(1)

        # Check for changes
        if not check_for_changes():
            print_warning("No changes detected. Aborting.")
            run_command(f"git checkout {args.base_branch or get_default_branch()}")
            run_command(f"git branch -D {branch_name}")
            sys.exit(0)

        # Stage changes
        stage_changes()

        # Run tests
        if not args.skip_tests:
            tests_passed, test_output = run_tests(fast=args.fast)

            if not tests_passed:
                print_error("Tests failed. Fix issues and try again.")
                print_info(f"Branch {branch_name} preserved for debugging")
                sys.exit(1)
        else:
            print_warning("Skipping tests (not recommended)")
            test_output = "Tests skipped"

        # Commit changes
        commit_changes(args.title)

        # Push branch
        push_branch(branch_name)

        # Create PR
        pr_url = create_pull_request(
            branch_name=branch_name,
            title=args.title,
            description=args.pr_description or args.title,
            test_output=test_output,
            base_branch=args.base_branch or get_default_branch(),
            draft=args.draft
        )

        print_header("Success!")
        print_success(f"PR created: {pr_url}")
        print_info("Remember: This PR requires human review before merging")

    except KeyboardInterrupt:
        print("\n")
        print_warning("Interrupted by user")
        response = input("Delete branch and cleanup? (y/N): ")
        if response.lower() == 'y':
            run_command(f"git checkout {args.base_branch or get_default_branch()}")
            run_command(f"git branch -D {branch_name}")
            print_success("Cleaned up")
        else:
            print_info(f"Branch {branch_name} preserved")
        sys.exit(1)
    except Exception as e:
        print_error(f"Unexpected error: {e}")
        print_info(f"Branch {branch_name} preserved for debugging")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
