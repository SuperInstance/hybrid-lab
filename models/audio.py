"""
Audio processing module with transcription and speaker diarization.

This module provides stub implementations that return deterministic fake transcripts
and speaker segments. In production, swap this for OpenAI Whisper or similar models.

How to swap for production (Whisper):
1. Install dependencies: pip install openai-whisper torch torchaudio
2. Replace transcribe() with:
   ```python
   import whisper

   def transcribe(audio_path: str, model_size: str = "base") -> Dict[str, Any]:
       model = whisper.load_model(model_size)
       result = model.transcribe(audio_path)

       return {
           "audio_path": audio_path,
           "transcript": result["text"],
           "language": result["language"],
           "segments": [
               {
                   "start": seg["start"],
                   "end": seg["end"],
                   "text": seg["text"]
               }
               for seg in result["segments"]
           ],
           "model": f"whisper-{model_size}",
           "timestamp": datetime.now().isoformat()
       }
   ```

3. For diarization, use pyannote.audio:
   ```python
   from pyannote.audio import Pipeline

   def diarize(audio_path: str) -> Dict[str, Any]:
       pipeline = Pipeline.from_pretrained("pyannote/speaker-diarization")
       diarization = pipeline(audio_path)

       segments = []
       for turn, _, speaker in diarization.itertracks(yield_label=True):
           segments.append({
               "speaker": speaker,
               "start": turn.start,
               "end": turn.end
           })

       return {"segments": segments, ...}
   ```
"""

import os
from typing import Dict, Any, List, Optional
from datetime import datetime
import hashlib


def transcribe(
    audio_path: str,
    model_hint: str = "base",
    language: Optional[str] = None
) -> Dict[str, Any]:
    """
    Transcribe audio file to text.

    Args:
        audio_path: Path to audio file (mp3, wav, m4a, etc.)
        model_hint: Model size hint (tiny, base, small, medium, large)
        language: Optional language code (en, es, fr, etc.)

    Returns:
        Transcription result with text, segments, and metadata

    Example:
        >>> result = transcribe("recording.mp3")
        >>> print(result["transcript"])
        'Today we caught a beautiful rainbow trout...'
    """
    # Validate audio file exists
    if not os.path.exists(audio_path):
        return {
            "error": f"Audio file not found: {audio_path}",
            "audio_path": audio_path,
            "transcript": "",
            "timestamp": datetime.now().isoformat()
        }

    # Check file size (32 KB limit per safety constraint)
    file_size = os.path.getsize(audio_path)
    if file_size > 32 * 1024:  # 32 KB
        return {
            "error": f"Audio file too large: {file_size} bytes (max 32 KB)",
            "audio_path": audio_path,
            "transcript": "",
            "timestamp": datetime.now().isoformat()
        }

    # Stub: Generate deterministic fake transcript based on filename
    filename = os.path.basename(audio_path)
    file_hash = hashlib.md5(filename.encode()).hexdigest()
    hash_int = int(file_hash[:8], 16)

    # Sample transcript templates
    templates = [
        "Today we caught a beautiful rainbow trout near the old bridge. The water was crystal clear and the fish was fighting hard. What a memorable day on the lake!",
        "This morning started early at sunrise. We tried several lures before finding the right one. The bass were really biting today, caught three keepers.",
        "Weather conditions were perfect for fishing. Light breeze, partly cloudy, water temperature around sixty five degrees. Caught a nice brown trout using a dry fly.",
        "The fishing log shows consistent catches this week. Water levels are good after recent rain. Recommend trying the north shore for better results.",
        "Note to self: the spinning reel needs maintenance. Today's catch was decent but the equipment could be better. Plan to upgrade next season."
    ]

    template_idx = hash_int % len(templates)
    transcript_text = templates[template_idx]

    # Generate time segments (split transcript into chunks)
    words = transcript_text.split()
    num_segments = min(len(words) // 5, 10)  # 5 words per segment, max 10 segments
    segments = []

    start_time = 0.0
    words_per_segment = len(words) // max(num_segments, 1)

    for i in range(num_segments):
        start_idx = i * words_per_segment
        end_idx = min((i + 1) * words_per_segment, len(words))
        segment_text = " ".join(words[start_idx:end_idx])

        duration = len(segment_text.split()) * 0.5  # ~0.5 seconds per word
        end_time = start_time + duration

        segments.append({
            "id": i,
            "start": round(start_time, 2),
            "end": round(end_time, 2),
            "text": segment_text
        })

        start_time = end_time

    # Detect language (stub)
    detected_language = language or ("en" if hash_int % 10 < 8 else "es")

    return {
        "audio_path": audio_path,
        "transcript": transcript_text,
        "language": detected_language,
        "segments": segments,
        "duration_seconds": round(start_time, 2),
        "model": f"whisper-{model_hint}-stub",
        "file_size_bytes": file_size,
        "timestamp": datetime.now().isoformat(),
        "note": "STUB: Replace with real Whisper transcription for production"
    }


def diarize(
    audio_path: str,
    min_speakers: int = 1,
    max_speakers: int = 5
) -> Dict[str, Any]:
    """
    Perform speaker diarization on audio file.

    Identifies "who spoke when" by segmenting audio into speaker turns.

    Args:
        audio_path: Path to audio file
        min_speakers: Minimum number of speakers to detect
        max_speakers: Maximum number of speakers to detect

    Returns:
        Speaker segments with timestamps and speaker IDs

    Example:
        >>> result = diarize("interview.wav")
        >>> for seg in result["segments"]:
        ...     print(f"{seg['speaker']}: {seg['start']}-{seg['end']}")
        SPEAKER_00: 0.0-5.2
        SPEAKER_01: 5.2-12.4
    """
    # Validate audio file exists
    if not os.path.exists(audio_path):
        return {
            "error": f"Audio file not found: {audio_path}",
            "audio_path": audio_path,
            "segments": [],
            "timestamp": datetime.now().isoformat()
        }

    # Check file size
    file_size = os.path.getsize(audio_path)
    if file_size > 32 * 1024:  # 32 KB
        return {
            "error": f"Audio file too large: {file_size} bytes (max 32 KB)",
            "audio_path": audio_path,
            "segments": [],
            "timestamp": datetime.now().isoformat()
        }

    # Stub: Generate deterministic speaker segments
    filename = os.path.basename(audio_path)
    file_hash = hashlib.md5(filename.encode()).hexdigest()
    hash_int = int(file_hash[:8], 16)

    # Determine number of speakers
    num_speakers = min(max_speakers, max(min_speakers, (hash_int % 3) + 1))

    # Generate speaker segments
    segments = []
    current_time = 0.0
    total_duration = 30.0 + (hash_int % 60)  # 30-90 seconds

    segment_id = 0
    while current_time < total_duration:
        # Randomly assign speaker
        speaker_id = f"SPEAKER_{(hash_int + segment_id) % num_speakers:02d}"

        # Segment duration between 2-10 seconds
        duration = 2.0 + ((hash_int + segment_id * 17) % 80) / 10.0
        end_time = min(current_time + duration, total_duration)

        segments.append({
            "segment_id": segment_id,
            "speaker": speaker_id,
            "start": round(current_time, 2),
            "end": round(end_time, 2),
            "duration": round(end_time - current_time, 2)
        })

        current_time = end_time
        segment_id += 1

        # Stop if we've generated enough segments
        if segment_id > 20:
            break

    # Calculate speaker statistics
    speaker_stats = {}
    for seg in segments:
        speaker = seg["speaker"]
        if speaker not in speaker_stats:
            speaker_stats[speaker] = {
                "total_duration": 0.0,
                "num_segments": 0
            }
        speaker_stats[speaker]["total_duration"] += seg["duration"]
        speaker_stats[speaker]["num_segments"] += 1

    return {
        "audio_path": audio_path,
        "segments": segments,
        "num_speakers": num_speakers,
        "speaker_stats": speaker_stats,
        "total_duration": round(total_duration, 2),
        "model": "pyannote-diarization-stub",
        "file_size_bytes": file_size,
        "timestamp": datetime.now().isoformat(),
        "note": "STUB: Replace with real pyannote.audio diarization for production"
    }


def extract_audio_features(audio_path: str) -> Dict[str, Any]:
    """
    Extract basic audio features for analysis.

    Args:
        audio_path: Path to audio file

    Returns:
        Audio features (sample rate, channels, duration, etc.)
    """
    if not os.path.exists(audio_path):
        return {
            "error": f"Audio file not found: {audio_path}"
        }

    file_size = os.path.getsize(audio_path)
    filename = os.path.basename(audio_path)
    file_hash = hashlib.md5(filename.encode()).hexdigest()
    hash_int = int(file_hash[:8], 16)

    # Stub: deterministic features
    return {
        "audio_path": audio_path,
        "sample_rate": 44100 if hash_int % 2 == 0 else 48000,
        "channels": 1 if hash_int % 3 == 0 else 2,
        "duration_seconds": 30.0 + (hash_int % 120),
        "bit_depth": 16 if hash_int % 2 == 0 else 24,
        "format": os.path.splitext(filename)[1].lower().replace(".", ""),
        "file_size_bytes": file_size,
        "timestamp": datetime.now().isoformat()
    }


def summarize_transcript(transcript: str, max_length: int = 100) -> str:
    """
    Summarize a transcript to a shorter version.

    Args:
        transcript: Full transcript text
        max_length: Maximum length of summary in characters

    Returns:
        Summarized text
    """
    if len(transcript) <= max_length:
        return transcript

    # Simple extractive summary: take first and last sentences
    sentences = [s.strip() for s in transcript.split(".") if s.strip()]

    if len(sentences) <= 2:
        return transcript[:max_length] + "..."

    summary = f"{sentences[0]}. ... {sentences[-1]}."

    if len(summary) > max_length:
        summary = summary[:max_length - 3] + "..."

    return summary
