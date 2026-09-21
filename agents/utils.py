"""
Shared utilities for agent workflows.

This module provides common utilities used across different agent implementations
including logging, data extraction, and content generation helpers.
"""

from typing import Any, Dict, List, Tuple


# Type aliases for clarity
TaskInput = Dict[str, Any]
LogEntry = str
FactList = List[str]


def extract_task_parameters(
    task_input: TaskInput,
    default_topic: str = "technology",
    default_num_facts: int = 3,
    default_style: str = "creative"
) -> Tuple[str, int, str]:
    """
    Extract and validate task parameters from input dictionary.

    Args:
        task_input: Dictionary with task parameters
        default_topic: Default topic if not specified
        default_num_facts: Default number of facts if not specified
        default_style: Default writing style if not specified

    Returns:
        Tuple of (topic, num_facts, style)

    Example:
        topic, num_facts, style = extract_task_parameters(
            {"topic": "AI", "num_facts": 5}
        )
    """
    topic = task_input.get("topic", default_topic)
    num_facts = task_input.get("num_facts", default_num_facts)
    style = task_input.get("style", default_style)

    return topic, num_facts, style


def create_log_entry(source: str, message: str) -> LogEntry:
    """
    Create a formatted log entry.

    Args:
        source: Source of the log (e.g., "System", "ResearcherAgent")
        message: Log message content

    Returns:
        Formatted log entry string

    Example:
        log = create_log_entry("ResearcherAgent", "Starting research...")
        # Returns: "[ResearcherAgent] Starting research..."
    """
    return f"[{source}] {message}"


def generate_simulated_facts(topic: str, num_facts: int) -> FactList:
    """
    Generate simulated research facts for a given topic.

    This is a stub implementation used when real LLM providers are not available.

    Args:
        topic: The research topic
        num_facts: Number of facts to generate

    Returns:
        List of simulated fact strings

    Example:
        facts = generate_simulated_facts("AI safety", 3)
    """
    # Base facts that are always included
    base_facts = [
        f"Fact 1: {topic.title()} has been a subject of intense study for decades.",
        f"Fact 2: Recent breakthroughs in {topic} have revolutionized the field.",
        f"Fact 3: Experts predict {topic} will continue to evolve rapidly.",
    ]

    # Add additional facts if needed
    additional_facts = []
    if num_facts > 3:
        for i in range(4, num_facts + 1):
            additional_facts.append(
                f"Fact {i}: Additional research findings about {topic}."
            )

    # Combine and return the requested number of facts
    all_facts = base_facts + additional_facts
    return all_facts[:num_facts]


def build_story_draft(
    topic: str,
    facts: FactList,
    style: str
) -> str:
    """
    Build a story draft from research facts.

    This is a stub implementation that creates a simple narrative structure
    incorporating the provided facts.

    Args:
        topic: The story topic
        facts: List of research facts to incorporate
        style: Writing style (e.g., "creative", "technical")

    Returns:
        Story draft string

    Example:
        draft = build_story_draft(
            "space exploration",
            ["Fact 1: ...", "Fact 2: ..."],
            "sci-fi"
        )
    """
    # Start with title and introduction
    draft = f"# A Story About {topic.title()}\n\n"
    draft += f"In the world of {topic}, mysteries abound. "

    # Incorporate facts into narrative
    for i, fact in enumerate(facts, 1):
        # Extract the fact content (after "Fact N: ")
        fact_content = fact.split(": ", 1)[1] if ": " in fact else fact

        if i == 1:
            # First fact: direct incorporation
            draft += f"{fact_content} "
        elif i == len(facts):
            # Last fact: emphasize importance
            draft += f"Most importantly, {fact_content.lower()} "
        else:
            # Middle facts: transitional incorporation
            draft += f"Furthermore, {fact_content.lower()} "

    # Add conclusion
    draft += f"\n\nThis {style} tale reminds us that {topic} continues to captivate "
    draft += "our imagination and push the boundaries of what's possible."

    return draft


def build_execution_metadata(
    topic: str,
    num_facts: int,
    style: str,
    agent_count: int = 2,
    status: str = "success"
) -> Dict[str, Any]:
    """
    Build execution metadata dictionary.

    Args:
        topic: Task topic
        num_facts: Number of facts generated
        style: Writing style used
        agent_count: Number of agents involved
        status: Execution status

    Returns:
        Metadata dictionary

    Example:
        metadata = build_execution_metadata("AI", 5, "technical")
    """
    return {
        "topic": topic,
        "num_facts": num_facts,
        "style": style,
        "agent_count": agent_count,
        "status": status
    }


def build_result_dict(
    draft: str,
    logs: List[LogEntry],
    facts: FactList,
    metadata: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Build the final result dictionary.

    Args:
        draft: Story draft content
        logs: List of log entries
        facts: List of research facts
        metadata: Execution metadata

    Returns:
        Result dictionary with all components

    Example:
        result = build_result_dict(draft, logs, facts, metadata)
    """
    return {
        "draft": draft,
        "logs": logs,
        "facts": facts,
        "metadata": metadata
    }
