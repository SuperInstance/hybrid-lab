"""
Executor prompt templates.

These prompts guide the LLM to generate code patches based on planner output.
"""

from typing import Dict, List, Optional


def render_executor_prompt(session) -> str:
    """
    Generate prompt for code generation based on planner output.

    Args:
        session: Session object with plan_steps in output_json

    Returns:
        Formatted prompt string
    """
    plan_steps = session.output_json.get("plan_steps", [])
    plan_text = session.output_json.get("plan_text", "")

    allowed_files = session.allowed_files or []
    allowed_files_str = ", ".join(allowed_files) if allowed_files else "Any files"

    max_patch_size = session.max_patch_size or 100.0

    prompt = f"""You are a software engineering code generator assistant.

# Task
**Title:** {session.title}
**Description:** {session.description or "No details provided."}

# Implementation Plan
The planner has already analyzed this task and provided the following plan:

"""

    # Add plan steps
    if plan_steps:
        prompt += "## Steps\n"
        for i, step in enumerate(plan_steps, 1):
            prompt += f"{i}. {step}\n"
        prompt += "\n"

    # Add full plan text if available
    if plan_text:
        prompt += "## Full Plan\n"
        prompt += plan_text[:2000]  # Truncate to 2000 chars
        if len(plan_text) > 2000:
            prompt += "\n... (truncated)"
        prompt += "\n\n"

    # Add constraints
    prompt += f"""# Constraints
- Allowed files: {allowed_files_str}
- Maximum patch size: {max_patch_size} KB per file
- Use best practices and idiomatic code
- Include docstrings and comments
- Follow existing code style

# Instructions
Generate complete, working code files to implement the plan above.

For each file you create or modify, use this format:

```
# File: path/to/file.py
```python
[complete file content]
```
```

**Important:**
1. Provide COMPLETE file contents, not just snippets or diffs
2. Each file should be self-contained and runnable
3. Include all necessary imports
4. Add docstrings for functions and classes
5. Follow Python best practices (PEP 8)
6. Keep files under {max_patch_size} KB each

Begin generating code:
"""

    return prompt


def render_executor_prompt_with_context(
    session,
    repo_files: Optional[Dict[str, str]] = None,
    test_requirements: Optional[List[str]] = None
) -> str:
    """
    Enhanced executor prompt with repository context and test requirements.

    Args:
        session: Session object with plan_steps
        repo_files: Dict of {file_path: content} for existing files to modify
        test_requirements: List of test requirements/assertions

    Returns:
        Enhanced prompt string
    """
    base_prompt = render_executor_prompt(session)

    # Add repository context
    if repo_files:
        context_section = "\n# Repository Context\n\n"
        context_section += "The following files already exist and may need modification:\n\n"

        for file_path, content in repo_files.items():
            context_section += f"## {file_path}\n"
            context_section += "```python\n"
            context_section += content[:500]  # Show first 500 chars
            if len(content) > 500:
                context_section += "\n... (truncated, total length: {} chars)".format(len(content))
            context_section += "\n```\n\n"

        # Insert before "Begin generating code:"
        base_prompt = base_prompt.replace(
            "Begin generating code:",
            context_section + "\nBegin generating code:"
        )

    # Add test requirements
    if test_requirements:
        test_section = "\n# Test Requirements\n\n"
        test_section += "Your implementation must satisfy these test requirements:\n\n"

        for i, req in enumerate(test_requirements, 1):
            test_section += f"{i}. {req}\n"

        test_section += "\n"

        # Insert before "Begin generating code:"
        base_prompt = base_prompt.replace(
            "Begin generating code:",
            test_section + "\nBegin generating code:"
        )

    return base_prompt


def render_patch_refinement_prompt(
    session,
    previous_patches: List[Dict],
    test_failures: List[str]
) -> str:
    """
    Generate prompt for refining patches based on test failures.

    Args:
        session: Session object
        previous_patches: List of previously generated patches
        test_failures: List of test failure messages

    Returns:
        Refinement prompt
    """
    prompt = f"""You are a software engineering debugging assistant.

# Task
**Title:** {session.title}

# Previous Attempt
Your previous code generation produced the following patches:

"""

    # List patches
    for i, patch in enumerate(previous_patches, 1):
        prompt += f"\n## Patch {i}: {patch['file_path']}\n"
        prompt += f"Content length: {len(patch.get('content', ''))} chars\n"

    # Add test failures
    prompt += "\n# Test Failures\n\n"
    prompt += "The following tests failed:\n\n"

    for i, failure in enumerate(test_failures, 1):
        prompt += f"{i}. {failure}\n"

    prompt += """

# Instructions
Analyze the test failures and generate corrected patches.

Use the same format as before:

```
# File: path/to/file.py
```python
[complete corrected file content]
```
```

Focus on:
1. Fixing the specific issues causing test failures
2. Maintaining backward compatibility
3. Not introducing new bugs
4. Following the original plan

Begin generating corrected code:
"""

    return prompt
