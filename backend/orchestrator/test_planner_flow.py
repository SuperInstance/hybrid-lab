#!/usr/bin/env python3
"""
End-to-end test script for planner workflow.

This script demonstrates the complete flow:
1. Create a session via POST /action
2. Connect to WebSocket to stream events
3. Approve the session
4. Watch planner execute and complete
5. Get final result

Usage:
    python test_planner_flow.py
"""

import asyncio
import json
import httpx
import websockets
from datetime import datetime

API_BASE_URL = "http://localhost:8000"
WS_BASE_URL = "ws://localhost:8000"


# Standalone end-to-end scenario script, not a unit test: its branch
# count is the number of steps in the scenario, and pytest does not
# collect it (it lives outside a tests/ directory).
async def test_planner_flow():  # noqa: C901
    """Run the complete planner flow test."""

    print("=" * 70)
    print("Planner Worker End-to-End Test")
    print("=" * 70)
    print()

    # Step 1: Create a session
    print("Step 1: Creating session...")
    print("-" * 70)

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{API_BASE_URL}/action",
            json={
                "title": "Add user authentication",
                "description": "Implement JWT-based authentication with login and signup endpoints",
                "model_hint": "local",
                "allowed_files": ["*.py"],
                "max_patch_size": 100.0,
            },
        )

        if response.status_code != 201:
            print(f"❌ Failed to create session: {response.status_code}")
            print(response.text)
            return

        data = response.json()
        session_id = data["session_id"]

        print(f"✓ Session created: {session_id}")
        print(f"  Status: {data['status']}")
        print()

    # Step 2: Connect to WebSocket
    print("Step 2: Connecting to WebSocket...")
    print("-" * 70)

    ws_url = f"{WS_BASE_URL}/ws/session/{session_id}/events"

    async with websockets.connect(ws_url) as websocket:
        print(f"✓ Connected to: {ws_url}")
        print()

        # Step 3: Approve session (triggers planner)
        print("Step 3: Approving session (triggers planner)...")
        print("-" * 70)

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{API_BASE_URL}/session/{session_id}/approve", json={"approved_by": "test_user"}
            )

            if response.status_code != 200:
                print(f"❌ Failed to approve: {response.status_code}")
                return

            print("✓ Session approved")
            print()

        # Step 4: Listen for WebSocket events
        print("Step 4: Streaming planner events...")
        print("-" * 70)

        event_count = 0
        completed = False

        try:
            async for message in websocket:
                event = json.loads(message)
                event_count += 1

                timestamp = datetime.fromisoformat(event["timestamp"]).strftime("%H:%M:%S")
                event_type = event.get("type", "unknown")
                msg = event.get("message", event.get("status", ""))

                # Color codes for terminal
                if event_type == "connected":
                    print(f"[{timestamp}] 🔗 {msg}")
                elif event_type == "status":
                    status_icon = {"processing": "⚙️ ", "completed": "✅", "failed": "❌"}.get(
                        event.get("status", ""), "📊"
                    )
                    print(f"[{timestamp}] {status_icon}  Status: {event.get('status', '')} - {msg}")

                    if event.get("status") in ["completed", "failed"]:
                        completed = True
                elif event_type == "log":
                    print(f"[{timestamp}] 📝 {msg}")

                # Exit after completion
                if completed:
                    break

        except websockets.exceptions.ConnectionClosed:
            print("\nWebSocket connection closed")

        print()
        print(f"✓ Received {event_count} events")
        print()

    # Step 5: Get final result
    print("Step 5: Getting final result...")
    print("-" * 70)

    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/session/{session_id}")

        if response.status_code != 200:
            print(f"❌ Failed to get session: {response.status_code}")
            return

        session = response.json()

        print(f"Session ID: {session['id']}")
        print(f"Status: {session['status']}")
        print(f"Title: {session['title']}")
        print(f"Approved: {session['approved']}")

        if session.get("output_json"):
            output = session["output_json"]
            print()
            print("Planner Output:")
            print(f"  Model: {output.get('model', 'unknown')}")
            print(f"  Provider: {output.get('provider', 'unknown')}")
            print(f"  Confidence: {output.get('confidence', 0.0)}")
            print(f"  Steps: {len(output.get('plan_steps', []))}")

            if output.get("plan_steps"):
                print()
                print("  Plan Steps:")
                for i, step in enumerate(output["plan_steps"][:5], 1):  # Show first 5
                    print(f"    {i}. {step}")
                if len(output["plan_steps"]) > 5:
                    print(f"    ... and {len(output['plan_steps']) - 5} more")

            print()
            print("  Plan Text (first 300 chars):")
            plan_text = output.get("plan_text", "")
            print(f"    {plan_text[:300]}...")

        if session.get("actual_cost"):
            print(f"\nCost: ${session['actual_cost']:.4f}")

    print()
    print("=" * 70)
    print("Test Complete!")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(test_planner_flow())
