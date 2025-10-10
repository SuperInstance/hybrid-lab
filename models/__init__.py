"""
Models package for local model implementations.

Includes:
- vision: Fish classification and computer vision tools
- audio: Transcription and speaker diarization tools
- local_model: Local LLM stub functions
"""

from models import vision, audio, local_model

__all__ = ["vision", "audio", "local_model"]
