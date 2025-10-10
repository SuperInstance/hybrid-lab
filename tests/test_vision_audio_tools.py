"""
Tests for vision and audio tools integrated with ModelAdapter.

Tests the full integration: ModelAdapter.call_tool() routing to vision and audio modules.
"""

import pytest
import os
import tempfile
from backend.app.model_adapter import ModelAdapter
from models.vision import FishClassifier, predict_fish
from models import audio


class TestVisionTools:
    """Test vision classification tools."""

    def test_fish_classifier_predict_basic(self):
        """Test basic fish classification prediction."""
        # Create a temporary image file
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"fake image data")
            image_path = f.name

        try:
            classifier = FishClassifier()
            result = classifier.predict(image_path)

            assert "detections" in result
            assert "image_path" in result
            assert "model" in result
            assert "timestamp" in result
            assert len(result["detections"]) >= 1

            # Check detection structure
            detection = result["detections"][0]
            assert "species" in detection
            assert "confidence" in detection
            assert "bbox" in detection
            assert detection["confidence"] > 0.0
            assert len(detection["bbox"]) == 4  # [x1, y1, x2, y2]
        finally:
            os.unlink(image_path)

    def test_fish_classifier_deterministic(self):
        """Test that predictions are deterministic based on filename."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False, prefix="test123") as f:
            f.write(b"fake image data")
            image_path = f.name

        try:
            classifier = FishClassifier()
            result1 = classifier.predict(image_path)
            result2 = classifier.predict(image_path)

            # Same filename should produce same detections
            assert result1["detections"] == result2["detections"]
        finally:
            os.unlink(image_path)

    def test_fish_classifier_file_size_limit(self):
        """Test that large files are rejected (32 KB limit)."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            # Write >32 KB
            f.write(b"x" * (33 * 1024))
            image_path = f.name

        try:
            classifier = FishClassifier()
            result = classifier.predict(image_path)

            assert "error" in result
            assert "too large" in result["error"].lower()
        finally:
            os.unlink(image_path)

    def test_fish_classifier_file_not_found(self):
        """Test handling of non-existent files."""
        classifier = FishClassifier()
        result = classifier.predict("/nonexistent/path/image.jpg")

        assert "error" in result
        assert "not found" in result["error"].lower()

    def test_fish_classifier_train(self):
        """Test training stub returns expected structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            classifier = FishClassifier()
            result = classifier.train(tmpdir, epochs=5, batch_size=8)

            assert result["status"] == "success"
            assert result["epochs"] == 5
            assert result["batch_size"] == 8
            assert "training_history" in result
            assert len(result["training_history"]) == 5
            assert "final_accuracy" in result
            assert result["final_accuracy"] > 0.0

    def test_fish_classifier_evaluate(self):
        """Test evaluation stub returns metrics."""
        with tempfile.TemporaryDirectory() as tmpdir:
            classifier = FishClassifier()
            result = classifier.evaluate(tmpdir)

            assert result["status"] == "success"
            assert "metrics" in result
            metrics = result["metrics"]
            assert "accuracy" in metrics
            assert "precision" in metrics
            assert "recall" in metrics
            assert "f1_score" in metrics

    def test_predict_fish_convenience_function(self):
        """Test convenience function for prediction."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"fake image")
            image_path = f.name

        try:
            result = predict_fish(image_path)
            assert "detections" in result
            assert len(result["detections"]) >= 1
        finally:
            os.unlink(image_path)


class TestAudioTools:
    """Test audio processing tools."""

    def test_audio_transcribe_basic(self):
        """Test basic audio transcription."""
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            f.write(b"fake audio data")
            audio_path = f.name

        try:
            result = audio.transcribe(audio_path)

            assert "transcript" in result
            assert "language" in result
            assert "segments" in result
            assert "model" in result
            assert len(result["transcript"]) > 0
            assert len(result["segments"]) >= 1

            # Check segment structure
            segment = result["segments"][0]
            assert "start" in segment
            assert "end" in segment
            assert "text" in segment
        finally:
            os.unlink(audio_path)

    def test_audio_transcribe_deterministic(self):
        """Test that transcription is deterministic."""
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False, prefix="audio123") as f:
            f.write(b"fake audio")
            audio_path = f.name

        try:
            result1 = audio.transcribe(audio_path)
            result2 = audio.transcribe(audio_path)

            assert result1["transcript"] == result2["transcript"]
            assert result1["segments"] == result2["segments"]
        finally:
            os.unlink(audio_path)

    def test_audio_transcribe_file_size_limit(self):
        """Test that large audio files are rejected."""
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            f.write(b"x" * (33 * 1024))  # >32 KB
            audio_path = f.name

        try:
            result = audio.transcribe(audio_path)

            assert "error" in result
            assert "too large" in result["error"].lower()
        finally:
            os.unlink(audio_path)

    def test_audio_transcribe_file_not_found(self):
        """Test handling of non-existent audio files."""
        result = audio.transcribe("/nonexistent/audio.mp3")

        assert "error" in result
        assert "not found" in result["error"].lower()

    def test_audio_diarize_basic(self):
        """Test speaker diarization."""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(b"fake audio data")
            audio_path = f.name

        try:
            result = audio.diarize(audio_path)

            assert "segments" in result
            assert "num_speakers" in result
            assert "speaker_stats" in result
            assert len(result["segments"]) >= 1

            # Check segment structure
            segment = result["segments"][0]
            assert "speaker" in segment
            assert "start" in segment
            assert "end" in segment
            assert segment["speaker"].startswith("SPEAKER_")
        finally:
            os.unlink(audio_path)

    def test_audio_diarize_min_max_speakers(self):
        """Test speaker detection respects min/max bounds."""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(b"fake audio")
            audio_path = f.name

        try:
            result = audio.diarize(audio_path, min_speakers=2, max_speakers=3)

            assert result["num_speakers"] >= 2
            assert result["num_speakers"] <= 3
        finally:
            os.unlink(audio_path)

    def test_audio_extract_features(self):
        """Test audio feature extraction."""
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            f.write(b"fake audio")
            audio_path = f.name

        try:
            result = audio.extract_audio_features(audio_path)

            assert "sample_rate" in result
            assert "channels" in result
            assert "duration_seconds" in result
            assert "format" in result
            assert result["sample_rate"] in [44100, 48000]
            assert result["channels"] in [1, 2]
        finally:
            os.unlink(audio_path)

    def test_audio_summarize_transcript(self):
        """Test transcript summarization."""
        long_transcript = "This is sentence one. This is sentence two. This is sentence three. This is sentence four."
        summary = audio.summarize_transcript(long_transcript, max_length=50)

        assert len(summary) <= 53  # max_length + "..."
        assert "..." in summary or len(summary) <= 50


class TestModelAdapterToolIntegration:
    """Test ModelAdapter.call_tool() integration with vision and audio."""

    @pytest.mark.asyncio
    async def test_call_tool_vision_predict(self):
        """Test calling vision.predict through ModelAdapter."""
        adapter = ModelAdapter(provider="local")

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            f.write(b"fake image")
            image_path = f.name

        try:
            result = await adapter.call_tool("vision.predict", {"path": image_path})

            assert result["success"] is True
            assert result["tool_name"] == "vision.predict"
            assert "result" in result
            assert "detections" in result["result"]
        finally:
            os.unlink(image_path)

    @pytest.mark.asyncio
    async def test_call_tool_vision_train(self):
        """Test calling vision.train through ModelAdapter."""
        adapter = ModelAdapter(provider="local")

        with tempfile.TemporaryDirectory() as tmpdir:
            result = await adapter.call_tool("vision.train", {
                "dataset_path": tmpdir,
                "epochs": 3
            })

            assert result["success"] is True
            assert result["tool_name"] == "vision.train"
            assert result["result"]["status"] == "success"
            assert result["result"]["epochs"] == 3

    @pytest.mark.asyncio
    async def test_call_tool_audio_transcribe(self):
        """Test calling audio.transcribe through ModelAdapter."""
        adapter = ModelAdapter(provider="local")

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            f.write(b"fake audio")
            audio_path = f.name

        try:
            result = await adapter.call_tool("audio.transcribe", {"path": audio_path})

            assert result["success"] is True
            assert result["tool_name"] == "audio.transcribe"
            assert "transcript" in result["result"]
            assert len(result["result"]["transcript"]) > 0
        finally:
            os.unlink(audio_path)

    @pytest.mark.asyncio
    async def test_call_tool_audio_diarize(self):
        """Test calling audio.diarize through ModelAdapter."""
        adapter = ModelAdapter(provider="local")

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(b"fake audio")
            audio_path = f.name

        try:
            result = await adapter.call_tool("audio.diarize", {
                "path": audio_path,
                "min_speakers": 2
            })

            assert result["success"] is True
            assert result["tool_name"] == "audio.diarize"
            assert "segments" in result["result"]
            assert result["result"]["num_speakers"] >= 2
        finally:
            os.unlink(audio_path)

    @pytest.mark.asyncio
    async def test_call_tool_unknown_tool(self):
        """Test that unknown tools return error."""
        adapter = ModelAdapter(provider="local")

        result = await adapter.call_tool("unknown.tool", {"param": "value"})

        assert result["success"] is False
        assert "error" in result
        assert "Unknown tool" in result["error"]

    @pytest.mark.asyncio
    async def test_call_tool_missing_required_param(self):
        """Test that missing required params return error."""
        adapter = ModelAdapter(provider="local")

        result = await adapter.call_tool("vision.predict", {})  # Missing "path"

        assert result["success"] is False
        assert "error" in result
        assert "Missing" in result["error"]


class TestToolDocumentation:
    """Test that documentation is accessible and complete."""

    def test_vision_module_docstring(self):
        """Test vision module has documentation."""
        import models.vision as vision_module

        assert vision_module.__doc__ is not None
        assert "YOLO" in vision_module.__doc__
        assert "swap" in vision_module.__doc__.lower()

    def test_audio_module_docstring(self):
        """Test audio module has documentation."""
        import models.audio as audio_module

        assert audio_module.__doc__ is not None
        assert "Whisper" in audio_module.__doc__
        assert "swap" in audio_module.__doc__.lower()

    def test_model_adapter_call_tool_docstring(self):
        """Test ModelAdapter.call_tool has comprehensive docs."""
        adapter = ModelAdapter()
        docstring = adapter.call_tool.__doc__

        assert docstring is not None
        assert "vision.predict" in docstring
        assert "audio.transcribe" in docstring
        assert "audio.diarize" in docstring
