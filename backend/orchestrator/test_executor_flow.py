#!/usr/bin/env python3
"""
End-to-end test script for executor workflow.

This script demonstrates the complete flow:
1. Create a session
2. Approve session (triggers planner)
3. Wait for planner to complete
4. Execute session (triggers executor)
5. Watch executor generate patches, apply them, and run tests
6. Get final result with patches and test results

Usage:
    python test_executor_flow.py
"""

import asyncio
import json
import httpx
import websockets
from datetime import datetime


API_BASE_URL = "http://localhost:8000"
WS_BASE_URL = "ws://localhost:8000"


async def test_executor_flow():
    """Run the complete executor flow test."""

    print("=" * 70)
    print("Executor Worker End-to-End Test")
    print("=" * 70)
    print()

    # Step 1: Create a session
    print("Step 1: Creating session...")
    print("-" * 70)

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{API_BASE_URL}/action",
            json={
                "title": "Create a simple calculator module",
                "description": "Implement a calculator.py with add, subtract, multiply, divide functions and corresponding tests",
                "model_hint": "local",
                "allowed_files": ["*.py"],
                "max_patch_size": 50.0
            }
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
                f"{API_BASE_URL}/session/{session_id}/approve",
                json={"approved_by": "test_user"}
            )

            if response.status_code != 200:
                print(f"❌ Failed to approve: {response.status_code}")
                return

            print(f"✓ Session approved")
            print()

        # Step 4: Watch planner complete
        print("Step 4: Streaming planner events...")
        print("-" * 70)

        planner_completed = False

        try:
            async for message in websocket:
                event = json.loads(message)
                timestamp = datetime.fromisoformat(event["timestamp"]).strftime("%H:%M:%S")
                event_type = event.get("type", "unknown")
                msg = event.get("message", event.get("status", ""))

                if event_type == "connected":
                    print(f"[{timestamp}] 🔗 {msg}")
                elif event_type == "status":
                    status_icon = {
                        "processing": "⚙️",
                        "completed": "✅",
                        "failed": "❌"
                    }.get(event.get("status", ""), "📊")
                    print(f"[{timestamp}] {status_icon}  Status: {event.get('status', '')} - {msg}")

                    if event.get("status") == "completed" and "[Planner]" in str(msg):
                        planner_completed = True
                        break
                elif event_type == "log":
                    print(f"[{timestamp}] 📝 {msg}")

                    if "[Planner] Generated plan with" in msg:
                        planner_completed = True

        except websockets.exceptions.ConnectionClosed:
            print("\nWebSocket connection closed")

        print()

        if not planner_completed:
            print("❌ Planner did not complete successfully")
            return

        print(f"✓ Planner completed")
        print()

        # Step 5: Trigger executor
        print("Step 5: Triggering executor...")
        print("-" * 70)

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{API_BASE_URL}/session/{session_id}/execute"
            )

            if response.status_code != 200:
                print(f"❌ Failed to execute: {response.status_code}")
                print(response.text)
                return

            print(f"✓ Executor triggered")
            print()

        # Step 6: Watch executor complete
        print("Step 6: Streaming executor events...")
        print("-" * 70)

        executor_completed = False
        executor_status = None

        try:
            async for message in websocket:
                event = json.loads(message)
                timestamp = datetime.fromisoformat(event["timestamp"]).strftime("%H:%M:%S")
                event_type = event.get("type", "unknown")
                msg = event.get("message", event.get("status", ""))

                if event_type == "status":
                    status_icon = {
                        "processing": "⚙️",
                        "completed": "✅",
                        "failed": "❌"
                    }.get(event.get("status", ""), "📊")
                    print(f"[{timestamp}] {status_icon}  Status: {event.get('status', '')} - {msg}")

                    if event.get("status") in ["completed", "failed"] and "[Executor]" in str(msg):
                        executor_completed = True
                        executor_status = event.get("status")
                        break
                elif event_type == "log":
                    if "[Executor]" in msg:
                        print(f"[{timestamp}] 📝 {msg}")

                    if "[Executor] Execution complete!" in msg:
                        executor_completed = True

        except websockets.exceptions.ConnectionClosed:
            print("\nWebSocket connection closed")

        print()
        print(f"✓ Executor completed")
        print()

    # Step 7: Get final result
    print("Step 7: Getting final result...")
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
        print()

        if session.get("output_json"):
            output = session["output_json"]

            # Planner output
            if "plan_steps" in output:
                print("Planner Output:")
                print(f"  Steps: {len(output.get('plan_steps', []))}")

                if output.get("plan_steps"):
                    print()
                    print("  Plan Steps:")
                    for i, step in enumerate(output["plan_steps"][:5], 1):
                        print(f"    {i}. {step}")
                    if len(output["plan_steps"]) > 5:
                        print(f"    ... and {len(output['plan_steps']) - 5} more")
                print()

            # Executor output
            if "executor_result" in output:
                executor_result = output["executor_result"]

                print("Executor Output:")
                print(f"  Patches applied: {executor_result.get('applied_count', 0)}")
                print(f"  Sandbox: {executor_result.get('sandbox_path', 'N/A')}")
                print()

                if "test_result" in executor_result:
                    test_result = executor_result["test_result"]
                    print("  Test Results:")
                    print(f"    Status: {test_result.get('status', 'unknown')}")
                    print(f"    Passed: {test_result.get('passed', 0)}")
                    print(f"    Failed: {test_result.get('failed', 0)}")
                    print()

                if executor_result.get("patches"):
                    print(f"  Generated Files:")
                    for patch in executor_result["patches"][:5]:
                        file_path = patch.get("file_path", "unknown")
                        content_len = len(patch.get("content", ""))
                        print(f"    - {file_path} ({content_len} bytes)")
                    if len(executor_result["patches"]) > 5:
                        print(f"    ... and {len(executor_result['patches']) - 5} more")
                print()

        if session.get("actual_cost"):
            print(f"Total Cost: ${session['actual_cost']:.4f}")

    print()
    print("=" * 70)
    print("Test Complete!")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(test_executor_flow())
