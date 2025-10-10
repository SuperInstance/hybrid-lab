"""
Tests for the writer team workflow (ResearcherAgent + WriterAgent).

Tests both the Python function and the CLI tool.
"""

import json
import subprocess
import pytest
from agents.autogen_adapter import run_writer_team


class TestRunWriterTeamFunction:
    """Test the run_writer_team function directly."""

    def test_basic_execution(self):
        """Test basic function execution with minimal input."""
        result = run_writer_team({"topic": "AI"})

        # Verify response structure
        assert isinstance(result, dict)
        assert "draft" in result
        assert "logs" in result
        assert "facts" in result
        assert "metadata" in result

    def test_response_shape(self):
        """Test that response has the expected shape and types."""
        result = run_writer_team({"topic": "space"})

        # Verify types
        assert isinstance(result["draft"], str)
        assert isinstance(result["logs"], list)
        assert isinstance(result["facts"], list)
        assert isinstance(result["metadata"], dict)

        # Verify non-empty
        assert len(result["draft"]) > 0
        assert len(result["logs"]) > 0
        assert len(result["facts"]) > 0

    def test_default_parameters(self):
        """Test default parameter values."""
        result = run_writer_team({})

        metadata = result["metadata"]
        assert metadata["topic"] == "technology"
        assert metadata["num_facts"] == 3
        assert metadata["style"] == "creative"

    def test_custom_topic(self):
        """Test with custom topic."""
        result = run_writer_team({"topic": "quantum computing"})

        metadata = result["metadata"]
        assert metadata["topic"] == "quantum computing"
        assert "quantum computing" in result["draft"].lower()

    def test_custom_num_facts(self):
        """Test with custom number of facts."""
        result = run_writer_team({"topic": "ocean", "num_facts": 5})

        assert len(result["facts"]) == 5
        assert result["metadata"]["num_facts"] == 5

    def test_custom_style(self):
        """Test with custom writing style."""
        result = run_writer_team({"topic": "robots", "style": "sci-fi"})

        assert result["metadata"]["style"] == "sci-fi"

    def test_all_custom_parameters(self):
        """Test with all parameters customized."""
        result = run_writer_team({
            "topic": "time travel",
            "num_facts": 4,
            "style": "mysterious"
        })

        assert result["metadata"]["topic"] == "time travel"
        assert result["metadata"]["num_facts"] == 4
        assert result["metadata"]["style"] == "mysterious"
        assert len(result["facts"]) == 4

    def test_logs_contain_agent_names(self):
        """Test that logs contain agent interaction traces."""
        result = run_writer_team({"topic": "test"})

        logs_text = " ".join(result["logs"])
        assert "ResearcherAgent" in logs_text
        assert "WriterAgent" in logs_text

    def test_facts_are_strings(self):
        """Test that all facts are strings."""
        result = run_writer_team({"topic": "test"})

        for fact in result["facts"]:
            assert isinstance(fact, str)
            assert len(fact) > 0

    def test_metadata_fields(self):
        """Test metadata contains all expected fields."""
        result = run_writer_team({"topic": "test"})

        metadata = result["metadata"]
        required_fields = ["topic", "num_facts", "style", "agent_count", "status"]

        for field in required_fields:
            assert field in metadata

        assert metadata["agent_count"] == 2
        assert metadata["status"] == "success"

    def test_draft_is_narrative(self):
        """Test that draft is a coherent narrative."""
        result = run_writer_team({"topic": "dragons"})

        draft = result["draft"]

        # Should be substantial
        assert len(draft) > 50

        # Should contain the topic
        assert "dragon" in draft.lower()


class TestRunWriterTeamCLI:
    """Test the CLI tool."""

    CLI_PATH = "agents/run_writer_team.py"

    def test_cli_basic_execution(self):
        """Test CLI with basic JSON input."""
        input_json = '{"topic": "testing"}'

        result = subprocess.run(
            ["python", self.CLI_PATH, input_json],
            capture_output=True,
            text=True
        )

        assert result.returncode == 0
        output = json.loads(result.stdout)

        # Verify structure
        assert "draft" in output
        assert "logs" in output
        assert "facts" in output
        assert "metadata" in output

    def test_cli_with_stdin(self):
        """Test CLI with JSON from stdin."""
        input_json = '{"topic": "stdin test"}'

        result = subprocess.run(
            ["python", self.CLI_PATH],
            input=input_json,
            capture_output=True,
            text=True
        )

        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output["metadata"]["topic"] == "stdin test"

    def test_cli_pretty_output(self):
        """Test CLI with --pretty flag."""
        input_json = '{"topic": "pretty"}'

        result = subprocess.run(
            ["python", self.CLI_PATH, input_json, "--pretty"],
            capture_output=True,
            text=True
        )

        assert result.returncode == 0

        # Pretty-printed JSON should have indentation
        assert "\n" in result.stdout
        assert "  " in result.stdout

        # Should still be valid JSON
        output = json.loads(result.stdout)
        assert "draft" in output

    def test_cli_logs_only_flag(self):
        """Test CLI with --logs-only flag."""
        input_json = '{"topic": "logs"}'

        result = subprocess.run(
            ["python", self.CLI_PATH, input_json, "--logs-only"],
            capture_output=True,
            text=True
        )

        assert result.returncode == 0

        # Output should not be JSON
        with pytest.raises(json.JSONDecodeError):
            json.loads(result.stdout)

        # Should contain log entries
        assert "ResearcherAgent" in result.stdout or "WriterAgent" in result.stdout

    def test_cli_draft_only_flag(self):
        """Test CLI with --draft-only flag."""
        input_json = '{"topic": "draft"}'

        result = subprocess.run(
            ["python", self.CLI_PATH, input_json, "--draft-only"],
            capture_output=True,
            text=True
        )

        assert result.returncode == 0

        # Output should not be JSON
        with pytest.raises(json.JSONDecodeError):
            json.loads(result.stdout)

        # Should contain story text
        assert len(result.stdout) > 50

    def test_cli_invalid_json(self):
        """Test CLI with invalid JSON input."""
        invalid_json = '{"topic": invalid}'

        result = subprocess.run(
            ["python", self.CLI_PATH, invalid_json],
            capture_output=True,
            text=True
        )

        assert result.returncode != 0
        assert "Invalid JSON" in result.stderr

    def test_cli_non_dict_json(self):
        """Test CLI with JSON that's not a dictionary."""
        array_json = '["not", "a", "dict"]'

        result = subprocess.run(
            ["python", self.CLI_PATH, array_json],
            capture_output=True,
            text=True
        )

        assert result.returncode != 0
        assert "must be a JSON object" in result.stderr

    def test_cli_empty_input(self):
        """Test CLI with empty JSON object (uses defaults)."""
        result = subprocess.run(
            ["python", self.CLI_PATH, "{}"],
            capture_output=True,
            text=True
        )

        assert result.returncode == 0
        output = json.loads(result.stdout)

        # Should use defaults
        assert output["metadata"]["topic"] == "technology"
        assert output["metadata"]["num_facts"] == 3

    def test_cli_with_all_parameters(self):
        """Test CLI with all custom parameters."""
        input_json = json.dumps({
            "topic": "cli test",
            "num_facts": 5,
            "style": "dramatic"
        })

        result = subprocess.run(
            ["python", self.CLI_PATH, input_json],
            capture_output=True,
            text=True
        )

        assert result.returncode == 0
        output = json.loads(result.stdout)

        assert output["metadata"]["topic"] == "cli test"
        assert output["metadata"]["num_facts"] == 5
        assert output["metadata"]["style"] == "dramatic"
        assert len(output["facts"]) == 5

    def test_cli_output_is_valid_json_by_default(self):
        """Test that default CLI output is valid JSON."""
        input_json = '{"topic": "validation"}'

        result = subprocess.run(
            ["python", self.CLI_PATH, input_json],
            capture_output=True,
            text=True
        )

        assert result.returncode == 0

        # Should parse as valid JSON
        output = json.loads(result.stdout)
        assert isinstance(output, dict)


class TestIntegration:
    """Integration tests for the complete workflow."""

    def test_end_to_end_workflow(self):
        """Test complete workflow from input to output."""
        task_input = {
            "topic": "artificial intelligence",
            "num_facts": 4,
            "style": "futuristic"
        }

        result = run_writer_team(task_input)

        # Verify complete workflow
        assert result["metadata"]["status"] == "success"
        assert len(result["facts"]) == 4
        assert len(result["logs"]) >= 4  # At least init, research, write, complete
        assert "artificial intelligence" in result["draft"].lower()

    def test_function_and_cli_consistency(self):
        """Test that function and CLI produce consistent results."""
        task_input = {"topic": "consistency test", "num_facts": 3}

        # Call function directly
        func_result = run_writer_team(task_input)

        # Call via CLI
        cli_result = subprocess.run(
            ["python", "agents/run_writer_team.py", json.dumps(task_input)],
            capture_output=True,
            text=True
        )

        cli_output = json.loads(cli_result.stdout)

        # Compare structures
        assert set(func_result.keys()) == set(cli_output.keys())
        assert func_result["metadata"]["topic"] == cli_output["metadata"]["topic"]
        assert len(func_result["facts"]) == len(cli_output["facts"])

    def test_multiple_sequential_runs(self):
        """Test running multiple workflows sequentially."""
        topics = ["space", "ocean", "forest"]

        for topic in topics:
            result = run_writer_team({"topic": topic})
            assert result["metadata"]["status"] == "success"
            assert topic in result["draft"].lower()
