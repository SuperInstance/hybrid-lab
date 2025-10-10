#!/usr/bin/env python3
"""
End-to-end test script for refinement workflow.

This script demonstrates the complete flow:
1. Create a session with intentionally broken code
2. Approve session (triggers planner)
3. Execute session (triggers executor with failing tests)
4. Refine session (triggers refinement to fix failures)
5. Watch refinement iterate up to 3 times
6. Get final result with all iterations tracked

Usage:
    python test_refinement_flow.py
"""

import asyncio
import json
import httpx
import websockets
from datetime import datetime


API_BASE_URL = "http://localhost:8000"
WS_BASE_URL = "ws://localhost:8000"


async def test_refinement_flow():
    """Run the complete refinement flow test."""

    print("=" * 70)
    print("Refinement Worker End-to-End Test")
    print("=" * 70)
    print()

    # Step 1: Create a session with a task that will likely fail initially
    print("Step 1: Creating session (with complex requirements)...")
    print("-" * 70)

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{API_BASE_URL}/action",
            json={
                "title": "Create a division calculator with error handling",
                "description": """
                    Implement calculator.py with a divide function that:
                    1. Handles division by zero gracefully
                    2. Validates input types (must be numbers)
                    3. Returns proper error messages
                    4. Has comprehensive tests including edge cases
                """,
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
        print()

    # Step 2: Connect to WebSocket
    print("Step 2: Connecting to WebSocket...")
    print("-" * 70)

    ws_url = f"{WS_BASE_URL}/ws/session/{session_id}/events"

    async with websockets.connect(ws_url) as websocket:
        print(f"✓ Connected to: {ws_url}")
        print()

        # Step 3: Approve (triggers planner)
        print("Step 3: Approving session...")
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

        # Step 4: Watch planner
        print("Step 4: Watching planner...")
        print("-" * 70)

        planner_completed = False

        try:
            async for message in websocket:
                event = json.loads(message)
                timestamp = datetime.fromisoformat(event["timestamp"]).strftime("%H:%M:%S")
                msg = event.get("message", "")

                if "[Planner]" in msg:
                    print(f"[{timestamp}] {msg}")

                if event.get("type") == "status" and event.get("status") == "completed":
                    planner_completed = True
                    print(f"[{timestamp}] ✅ Planner completed")
                    break

        except websockets.exceptions.ConnectionClosed:
            pass

        print()

        if not planner_completed:
            print("❌ Planner did not complete")
            return

        # Step 5: Execute (triggers executor)
        print("Step 5: Executing session...")
        print("-" * 70)

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{API_BASE_URL}/session/{session_id}/execute"
            )

            if response.status_code != 200:
                print(f"❌ Failed to execute: {response.status_code}")
                return

            print(f"✓ Executor triggered")
            print()

        # Step 6: Watch executor
        print("Step 6: Watching executor...")
        print("-" * 70)

        executor_completed = False
        executor_failed = False

        try:
            async for message in websocket:
                event = json.loads(message)
                timestamp = datetime.fromisoformat(event["timestamp"]).strftime("%H:%M:%S")
                msg = event.get("message", "")

                if "[Executor]" in msg:
                    print(f"[{timestamp}] {msg}")

                if event.get("type") == "status":
                    status_val = event.get("status")
                    if status_val == "completed":
                        executor_completed = True
                        print(f"[{timestamp}] ✅ Executor completed")
                        break
                    elif status_val == "failed":
                        executor_failed = True
                        print(f"[{timestamp}] ❌ Executor failed (tests failed)")
                        break

        except websockets.exceptions.ConnectionClosed:
            pass

        print()

        # Step 7: Check if tests failed (if so, trigger refinement)
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{API_BASE_URL}/session/{session_id}")
            session = response.json()

            executor_result = session.get("output_json", {}).get("executor_result", {})
            test_result = executor_result.get("test_result", {})

            if test_result.get("status") != "failed":
                print("⚠️  Tests did not fail as expected for refinement demo")
                print(f"   Test status: {test_result.get('status')}")
                print("   Refinement is only triggered when tests fail.")
                print()
                return

        # Step 8: Trigger refinement
        print("Step 7: Triggering refinement...")
        print("-" * 70)

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{API_BASE_URL}/session/{session_id}/refine"
            )

            if response.status_code != 200:
                print(f"❌ Failed to refine: {response.status_code}")
                print(response.text)
                return

            refine_data = response.json()
            print(f"✓ Refinement triggered (iteration {refine_data['iteration']}/{refine_data['max_iterations']})")
            print()

        # Step 9: Watch refinement
        print("Step 8: Watching refinement (iteration 1)...")
        print("-" * 70)

        refinement_completed = False

        try:
            async for message in websocket:
                event = json.loads(message)
                timestamp = datetime.fromisoformat(event["timestamp"]).strftime("%H:%M:%S")
                msg = event.get("message", "")

                if "[Refinement]" in msg:
                    print(f"[{timestamp}] {msg}")

                if event.get("type") == "status":
                    status_val = event.get("status")
                    if status_val in ["completed", "failed"]:
                        refinement_completed = True
                        if status_val == "completed":
                            print(f"[{timestamp}] ✅ Refinement succeeded!")
                        else:
                            print(f"[{timestamp}] ⚠️  Refinement iteration completed but still has failures")
                        break

        except websockets.exceptions.ConnectionClosed:
            pass

        print()

    # Step 10: Get final result
    print("Step 9: Getting final result...")
    print("-" * 70)

    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/session/{session_id}")
        session = response.json()

        print(f"Session ID: {session['id']}")
        print(f"Final Status: {session['status']}")
        print()

        if session.get("output_json"):
            output = session["output_json"]

            # Show executor result
            if "executor_result" in output:
                exec_result = output["executor_result"]
                test_result = exec_result.get("test_result", {})

                print("Executor (Initial Attempt):")
                print(f"  Patches: {exec_result.get('applied_count', 0)}")
                print(f"  Test Status: {test_result.get('status')}")
                print(f"  Passed: {test_result.get('passed', 0)}")
                print(f"  Failed: {test_result.get('failed', 0)}")
                print()

            # Show refinement iterations
            if "refinement_iterations" in output:
                iterations = output["refinement_iterations"]
                print(f"Refinement Iterations: {len(iterations)}")
                print()

                for iter_data in iterations:
                    iter_num = iter_data.get("iteration", 0)
                    print(f"  Iteration {iter_num}:")

                    if "error" in iter_data:
                        print(f"    Error: {iter_data['error']}")
                    else:
                        test_res = iter_data.get("test_result", {})
                        print(f"    Patches: {len(iter_data.get('patches', []))}")
                        print(f"    Test Status: {test_res.get('status')}")
                        print(f"    Passed: {test_res.get('passed', 0)}")
                        print(f"    Failed: {test_res.get('failed', 0)}")
                        print(f"    Sandbox: {iter_data.get('sandbox_path', 'N/A')}")

                    print()

            # Show suggestions for next steps
            if session['status'] == 'failed':
                iterations_count = len(session.get("output_json", {}).get("refinement_iterations", []))
                print(f"💡 Next steps:")
                if iterations_count < 3:
                    print(f"   - Run POST /session/{session_id}/refine again for iteration {iterations_count + 1}")
                    print(f"   - Maximum {3 - iterations_count} more iteration(s) allowed")
                else:
                    print(f"   - Maximum iterations (3) reached")
                    print(f"   - Consider manual code review or adjusting requirements")
                print()

    print("=" * 70)
    print("Test Complete!")
    print("=" * 70)
    print()
    print("Summary:")
    print("  1. Created session with complex requirements")
    print("  2. Planner generated implementation plan")
    print("  3. Executor generated code (with potential test failures)")
    print("  4. Refinement analyzed failures and generated improved code")
    print("  5. Up to 3 refinement iterations allowed per session")
    print()


if __name__ == "__main__":
    asyncio.run(test_refinement_flow())
