#!/usr/bin/env python3
"""
CLI tool for running the writer team workflow.

This script accepts JSON input and invokes the two-agent AutoGen workflow
(ResearcherAgent + WriterAgent) to produce a story draft.

Usage:
    # From command line with JSON string
    python agents/run_writer_team.py '{"topic": "space exploration", "num_facts": 5}'

    # From stdin
    echo '{"topic": "AI", "style": "sci-fi"}' | python agents/run_writer_team.py

    # With file input
    python agents/run_writer_team.py < input.json

    # Minimal input (uses defaults)
    python agents/run_writer_team.py '{}'

Examples:
    python agents/run_writer_team.py '{"topic": "quantum computing"}'
    python agents/run_writer_team.py '{"topic": "ocean", "num_facts": 4, "style": "poetic"}'
"""

import sys
import json
import argparse
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from agents.autogen_adapter import run_writer_team


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Run writer team workflow with ResearcherAgent and WriterAgent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s '{"topic": "space exploration"}'
  %(prog)s '{"topic": "AI", "num_facts": 5, "style": "sci-fi"}'
  echo '{"topic": "ocean"}' | %(prog)s
        """
    )

    parser.add_argument(
        "input",
        nargs="?",
        help="JSON input string or read from stdin if not provided",
        default=None
    )

    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print the JSON output"
    )

    parser.add_argument(
        "--logs-only",
        action="store_true",
        help="Output only the conversation logs"
    )

    parser.add_argument(
        "--draft-only",
        action="store_true",
        help="Output only the story draft"
    )

    args = parser.parse_args()

    # Read input
    try:
        if args.input:
            # Input provided as command-line argument
            input_data = json.loads(args.input)
        else:
            # Read from stdin
            if sys.stdin.isatty():
                print("Error: No input provided. Provide JSON as argument or via stdin.",
                      file=sys.stderr)
                print("\nUsage examples:", file=sys.stderr)
                print('  python agents/run_writer_team.py \'{"topic": "space"}\'',
                      file=sys.stderr)
                print('  echo \'{"topic": "AI"}\' | python agents/run_writer_team.py',
                      file=sys.stderr)
                sys.exit(1)

            input_text = sys.stdin.read().strip()
            if not input_text:
                input_data = {}
            else:
                input_data = json.loads(input_text)

    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON input: {e}", file=sys.stderr)
        sys.exit(1)

    # Validate input structure
    if not isinstance(input_data, dict):
        print("Error: Input must be a JSON object (dictionary)", file=sys.stderr)
        sys.exit(1)

    # Run the writer team workflow
    try:
        result = run_writer_team(input_data)
    except Exception as e:
        print(f"Error: Workflow execution failed: {e}", file=sys.stderr)
        sys.exit(1)

    # Output based on flags
    if args.logs_only:
        for log_entry in result.get("logs", []):
            print(log_entry)
    elif args.draft_only:
        print(result.get("draft", ""))
    else:
        # Output full JSON result
        if args.pretty:
            print(json.dumps(result, indent=2))
        else:
            print(json.dumps(result))


if __name__ == "__main__":
    main()
