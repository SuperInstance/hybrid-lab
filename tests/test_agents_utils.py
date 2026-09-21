"""
Tests for agents.utils module.

Tests the shared utility functions used across agent implementations.
"""

import pytest
from agents.utils import (
    extract_task_parameters,
    create_log_entry,
    generate_simulated_facts,
    build_story_draft,
    build_execution_metadata,
    build_result_dict,
)


class TestExtractTaskParameters:
    """Test task parameter extraction."""

    def test_default_parameters(self):
        """Test extraction with all default values."""
        topic, num_facts, style = extract_task_parameters({})
        assert topic == "technology"
        assert num_facts == 3
        assert style == "creative"

    def test_partial_parameters(self):
        """Test extraction with some custom values."""
        topic, num_facts, style = extract_task_parameters({
            "topic": "AI safety"
        })
        assert topic == "AI safety"
        assert num_facts == 3
        assert style == "creative"

    def test_all_custom_parameters(self):
        """Test extraction with all custom values."""
        topic, num_facts, style = extract_task_parameters({
            "topic": "quantum computing",
            "num_facts": 7,
            "style": "technical"
        })
        assert topic == "quantum computing"
        assert num_facts == 7
        assert style == "technical"

    def test_custom_defaults(self):
        """Test extraction with custom default values."""
        topic, num_facts, style = extract_task_parameters(
            {},
            default_topic="biology",
            default_num_facts=5,
            default_style="academic"
        )
        assert topic == "biology"
        assert num_facts == 5
        assert style == "academic"


class TestCreateLogEntry:
    """Test log entry creation."""

    def test_basic_log_entry(self):
        """Test basic log entry format."""
        log = create_log_entry("System", "Starting process")
        assert log == "[System] Starting process"

    def test_agent_log_entry(self):
        """Test agent log entry format."""
        log = create_log_entry("ResearcherAgent", "Research complete")
        assert log == "[ResearcherAgent] Research complete"

    def test_multiline_message(self):
        """Test log entry with multiline message."""
        log = create_log_entry("Writer", "Line 1\nLine 2")
        assert log == "[Writer] Line 1\nLine 2"

    def test_empty_message(self):
        """Test log entry with empty message."""
        log = create_log_entry("System", "")
        assert log == "[System] "


class TestGenerateSimulatedFacts:
    """Test simulated fact generation."""

    def test_generate_three_facts(self):
        """Test generating default number of facts."""
        facts = generate_simulated_facts("AI", 3)
        assert len(facts) == 3
        assert all(isinstance(f, str) for f in facts)
        assert "AI" in facts[0] or "Ai" in facts[0]

    def test_generate_one_fact(self):
        """Test generating single fact."""
        facts = generate_simulated_facts("blockchain", 1)
        assert len(facts) == 1
        assert "blockchain" in facts[0] or "Blockchain" in facts[0]

    def test_generate_many_facts(self):
        """Test generating more than base facts."""
        facts = generate_simulated_facts("robotics", 7)
        assert len(facts) == 7
        assert all(isinstance(f, str) for f in facts)

    def test_topic_included_in_facts(self):
        """Test that topic is mentioned in facts."""
        topic = "quantum computing"
        facts = generate_simulated_facts(topic, 3)
        # At least one fact should mention the topic
        assert any(topic.lower() in fact.lower() for fact in facts)

    def test_facts_are_numbered(self):
        """Test that facts have numbering."""
        facts = generate_simulated_facts("AI", 5)
        assert "Fact 1:" in facts[0]
        assert "Fact 2:" in facts[1]
        assert "Fact 5:" in facts[4]


class TestBuildStoryDraft:
    """Test story draft building."""

    def test_basic_draft(self):
        """Test building basic story draft."""
        facts = [
            "Fact 1: AI is powerful.",
            "Fact 2: AI is evolving.",
            "Fact 3: AI is important."
        ]
        draft = build_story_draft("AI", facts, "creative")

        # Note: .title() converts "AI" to "Ai"
        assert "# A Story About Ai" in draft
        assert "AI is powerful" in draft
        assert "ai is evolving" in draft.lower()
        assert "ai is important" in draft.lower()
        assert "creative" in draft

    def test_single_fact_draft(self):
        """Test draft with single fact."""
        facts = ["Fact 1: Space is vast."]
        draft = build_story_draft("space", facts, "sci-fi")

        assert "# A Story About Space" in draft
        assert "Space is vast" in draft
        assert "sci-fi" in draft

    def test_many_facts_draft(self):
        """Test draft with many facts."""
        facts = [
            f"Fact {i}: Detail {i}" for i in range(1, 6)
        ]
        draft = build_story_draft("technology", facts, "informative")

        assert "# A Story About Technology" in draft
        assert "Detail 1" in draft
        assert "detail 5" in draft.lower()

    def test_different_styles(self):
        """Test drafts with different styles."""
        facts = ["Fact 1: Test fact."]

        creative = build_story_draft("topic", facts, "creative")
        assert "creative" in creative

        technical = build_story_draft("topic", facts, "technical")
        assert "technical" in technical

    def test_topic_capitalization(self):
        """Test topic is properly capitalized in title."""
        draft = build_story_draft("quantum physics", ["Fact 1: Test"], "academic")
        assert "# A Story About Quantum Physics" in draft


class TestBuildExecutionMetadata:
    """Test execution metadata building."""

    def test_default_metadata(self):
        """Test building metadata with defaults."""
        metadata = build_execution_metadata("AI", 5, "creative")

        assert metadata["topic"] == "AI"
        assert metadata["num_facts"] == 5
        assert metadata["style"] == "creative"
        assert metadata["agent_count"] == 2
        assert metadata["status"] == "success"

    def test_custom_metadata(self):
        """Test building metadata with custom values."""
        metadata = build_execution_metadata(
            "blockchain",
            3,
            "technical",
            agent_count=4,
            status="processing"
        )

        assert metadata["topic"] == "blockchain"
        assert metadata["num_facts"] == 3
        assert metadata["style"] == "technical"
        assert metadata["agent_count"] == 4
        assert metadata["status"] == "processing"


class TestBuildResultDict:
    """Test result dictionary building."""

    def test_build_complete_result(self):
        """Test building complete result dictionary."""
        draft = "Test draft"
        logs = ["[System] Start", "[Agent] Complete"]
        facts = ["Fact 1", "Fact 2"]
        metadata = {"status": "success"}

        result = build_result_dict(draft, logs, facts, metadata)

        assert result["draft"] == draft
        assert result["logs"] == logs
        assert result["facts"] == facts
        assert result["metadata"] == metadata
        assert len(result) == 4

    def test_build_with_empty_collections(self):
        """Test building result with empty lists."""
        result = build_result_dict("", [], [], {})

        assert result["draft"] == ""
        assert result["logs"] == []
        assert result["facts"] == []
        assert result["metadata"] == {}


class TestIntegrationScenarios:
    """Test realistic integration scenarios."""

    def test_complete_workflow(self):
        """Test complete workflow using all utilities."""
        # Extract parameters
        task_input = {
            "topic": "machine learning",
            "num_facts": 4,
            "style": "educational"
        }
        topic, num_facts, style = extract_task_parameters(task_input)

        # Create logs
        logs = []
        logs.append(create_log_entry("System", f"Processing topic: {topic}"))

        # Generate facts
        facts = generate_simulated_facts(topic, num_facts)
        logs.append(create_log_entry("Researcher", f"Generated {len(facts)} facts"))

        # Build draft
        draft = build_story_draft(topic, facts, style)
        logs.append(create_log_entry("Writer", "Draft completed"))

        # Build metadata
        metadata = build_execution_metadata(topic, num_facts, style)

        # Build result
        result = build_result_dict(draft, logs, facts, metadata)

        # Verify complete result
        assert result["draft"]
        assert len(result["logs"]) == 3
        assert len(result["facts"]) == 4
        assert result["metadata"]["topic"] == "machine learning"
        assert result["metadata"]["status"] == "success"

    def test_minimal_workflow(self):
        """Test workflow with minimal/default parameters."""
        # Use all defaults
        topic, num_facts, style = extract_task_parameters({})

        # Quick workflow
        logs = [create_log_entry("System", "Start")]
        facts = generate_simulated_facts(topic, num_facts)
        draft = build_story_draft(topic, facts, style)
        metadata = build_execution_metadata(topic, num_facts, style)
        result = build_result_dict(draft, logs, facts, metadata)

        # Should work with defaults
        assert result["metadata"]["topic"] == "technology"
        assert len(result["facts"]) == 3
