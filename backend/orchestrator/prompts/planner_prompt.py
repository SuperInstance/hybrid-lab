"""
Planner prompt templates.

Generates prompts for the planner agent based on session data.
"""

from typing import Dict, Any


def render_planner_prompt(session) -> str:
    """
    Render planner prompt from session.

    Args:
        session: Session object from database

    Returns:
        Rendered prompt string
    """
    # Extract session data
    title = session.title
    description = session.description or "No additional details provided."
    allowed_files = session.allowed_files or []
    max_patch_size = session.max_patch_size or 100.0

    # Build prompt
    prompt = f"""You are a software engineering planner assistant. Your task is to analyze the following task and create a detailed implementation plan.

# Task
**Title:** {title}

**Description:**
{description}

# Constraints
- Allowed files: {', '.join(allowed_files) if allowed_files else 'No restrictions'}
- Maximum patch size: {max_patch_size} KB

# Instructions
Please provide a structured plan that includes:

1. **Analysis**: Understand the requirements and identify key components
2. **Steps**: Break down the task into numbered, actionable steps
3. **Files**: List files that need to be created or modified
4. **Tests**: Describe tests that should be added or updated
5. **Risks**: Identify potential risks or edge cases

# Output Format
Provide your response in the following structure:

## Analysis
[Your analysis of the task requirements]

## Implementation Steps
1. [First step]
2. [Second step]
3. [Continue...]

## Files to Modify/Create
- `path/to/file1.py`: [What changes are needed]
- `path/to/file2.py`: [What changes are needed]

## Tests to Add/Update
- [Test description 1]
- [Test description 2]

## Potential Risks
- [Risk 1 and mitigation]
- [Risk 2 and mitigation]

## Estimated Complexity
[Low/Medium/High] - [Brief justification]

Begin your plan:"""

    return prompt


def render_planner_prompt_with_context(
    session,
    repo_snapshot: Dict[str, Any] = None,
    failing_tests: list[str] = None
) -> str:
    """
    Render planner prompt with additional context.

    Args:
        session: Session object
        repo_snapshot: Repository snapshot with file contents
        failing_tests: List of failing test names

    Returns:
        Rendered prompt with context
    """
    base_prompt = render_planner_prompt(session)

    # Add repo snapshot if provided
    if repo_snapshot:
        files_context = "\n# Repository Context\n\n"
        files_context += "The following files are relevant:\n\n"

        for file_path, content in repo_snapshot.items():
            # Truncate content if too long
            if len(content) > 1000:
                content = content[:1000] + "\n... (truncated)"

            files_context += f"## {file_path}\n```\n{content}\n```\n\n"

        base_prompt = base_prompt.replace("Begin your plan:", files_context + "\nBegin your plan:")

    # Add failing tests if provided
    if failing_tests:
        tests_context = "\n# Failing Tests\n\n"
        tests_context += "The following tests are currently failing:\n\n"

        for test in failing_tests:
            tests_context += f"- {test}\n"

        tests_context += "\nYour plan should address these test failures.\n"

        base_prompt = base_prompt.replace("Begin your plan:", tests_context + "\nBegin your plan:")

    return base_prompt


def render_patch_review_prompt(patch_content: str, plan_steps: list[str]) -> str:
    """
    Render prompt for reviewing a generated patch against a plan.

    Args:
        patch_content: Git diff content
        plan_steps: Original plan steps

    Returns:
        Review prompt
    """
    prompt = f"""You are reviewing a code patch to ensure it aligns with the original plan.

# Original Plan Steps
{chr(10).join(f"{i+1}. {step}" for i, step in enumerate(plan_steps))}

# Proposed Patch
```diff
{patch_content}
```

# Review Task
Please review the patch and provide:

1. **Alignment**: Does the patch implement the plan steps? (Yes/No/Partial)
2. **Completeness**: Are all plan steps addressed? List any missing items.
3. **Quality**: Are there any code quality concerns?
4. **Risks**: Identify any potential issues with the changes.
5. **Recommendation**: Approve / Request Changes / Reject

Provide your review:"""

    return prompt
