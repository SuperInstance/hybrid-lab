#!/usr/bin/env python3
"""
Demo script for vision and audio tools.

Shows how to use FishClassifier and audio processing through ModelAdapter.
"""

import asyncio
import tempfile
from backend.app.model_adapter import ModelAdapter
from models.vision import FishClassifier
from models import audio


async def demo_vision():
    """Demonstrate vision tools."""
    print("=" * 70)
    print("VISION DEMO: Fish Classification")
    print("=" * 70)
    print()

    # Create a test image file
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False, prefix="fish_") as f:
        f.write(b"fake image data for testing")
        image_path = f.name

    print(f"1. Direct API (FishClassifier):")
    print("-" * 70)

    classifier = FishClassifier()
    result = classifier.predict(image_path)

    print(f"Image: {result['image_path']}")
    print(f"Model: {result['model']}")
    print(f"Detections: {len(result['detections'])}")
    print()

    for i, det in enumerate(result['detections'], 1):
        print(f"  Detection {i}:")
        print(f"    Species: {det['species']}")
        print(f"    Confidence: {det['confidence']}")
        print(f"    Bounding box: {det['bbox']}")
    print()

    print(f"2. Via ModelAdapter.call_tool():")
    print("-" * 70)

    adapter = ModelAdapter(provider="local")
    result = await adapter.call_tool("vision.predict", {"path": image_path})

    print(f"Success: {result['success']}")
    print(f"Tool: {result['tool_name']}")
    print(f"Provider: {result['provider']}")
    print(f"Detections: {len(result['result']['detections'])}")
    print()

    # Clean up
    import os
    os.unlink(image_path)


async def demo_audio():
    """Demonstrate audio tools."""
    print("=" * 70)
    print("AUDIO DEMO: Transcription & Diarization")
    print("=" * 70)
    print()

    # Create a test audio file
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False, prefix="audio_") as f:
        f.write(b"fake audio data for testing")
        audio_path = f.name

    print(f"1. Transcription:")
    print("-" * 70)

    result = audio.transcribe(audio_path)

    print(f"Audio: {result['audio_path']}")
    print(f"Language: {result['language']}")
    print(f"Duration: {result['duration_seconds']}s")
    print(f"Segments: {len(result['segments'])}")
    print()
    print("Transcript:")
    print(f"  {result['transcript'][:200]}...")
    print()

    print(f"2. Diarization:")
    print("-" * 70)

    result = audio.diarize(audio_path)

    print(f"Speakers: {result['num_speakers']}")
    print(f"Segments: {len(result['segments'])}")
    print()
    print("Speaker segments:")
    for seg in result['segments'][:5]:  # Show first 5
        print(f"  {seg['speaker']}: {seg['start']:.1f}s - {seg['end']:.1f}s ({seg['duration']:.1f}s)")
    print()

    print(f"3. Via ModelAdapter.call_tool():")
    print("-" * 70)

    adapter = ModelAdapter(provider="local")
    result = await adapter.call_tool("audio.transcribe", {"path": audio_path})

    print(f"Success: {result['success']}")
    print(f"Tool: {result['tool_name']}")
    print(f"Transcript length: {len(result['result']['transcript'])} chars")
    print()

    # Clean up
    import os
    os.unlink(audio_path)


async def main():
    """Run all demos."""
    await demo_vision()
    print()
    await demo_audio()

    print("=" * 70)
    print("PRODUCTION SWAP INSTRUCTIONS")
    print("=" * 70)
    print()
    print("Vision (YOLO):")
    print("  1. pip install ultralytics opencv-python-headless")
    print("  2. Replace predict() in models/vision.py (see docstring)")
    print()
    print("Audio (Whisper):")
    print("  1. pip install openai-whisper torch torchaudio")
    print("  2. Replace transcribe() in models/audio.py (see docstring)")
    print()
    print("Diarization (pyannote):")
    print("  1. pip install pyannote.audio")
    print("  2. Replace diarize() in models/audio.py (see docstring)")
    print()
    print("All swap instructions are documented in the module docstrings!")
    print()


if __name__ == "__main__":
    asyncio.run(main())
