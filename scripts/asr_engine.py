"""asr_engine.py — FunASR-based Chinese speech recognition engine.

Uses Paraformer-zh (large) for Chinese ASR with VAD and punctuation restoration.
Models are auto-downloaded from ModelScope on first use.

Audio formats supported: WAV, MP3, FLAC, M4A (auto-converted via soundfile/librosa).
"""
import logging
import os
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


class ASREngine:
    """FunASR-based Chinese speech recognition engine."""

    def __init__(self, model_dir: str = ""):
        """
        Initialize ASR engine.

        Args:
            model_dir: Directory for model cache. If empty, uses FunASR default.
        """
        self.model_dir = model_dir
        self.pipeline = None
        self._loaded = False

    def load(self) -> None:
        """Load the FunASR pipeline (paraformer + VAD + punctuation)."""
        if self._loaded:
            return

        try:
            from funasr import AutoModel
        except ImportError:
            raise ImportError(
                "请安装 FunASR: pip install funasr>=1.1.0"
            )

        logger.info("Loading FunASR Paraformer model...")

        # Set ModelScope cache dir
        if self.model_dir:
            os.environ.setdefault("MODELSCOPE_CACHE", os.path.join(
                os.path.dirname(self.model_dir), "modelscope_cache"
            ))

        # Load the full pipeline: ASR + VAD + Punctuation
        # The model ID already includes VAD and Punctuation components
        # FunASR auto-downloads models from ModelScope on first use
        self.pipeline = AutoModel(
            model="iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404",
            device="cpu",  # FunASR runs on CPU (OpenVINO handles LLM acceleration)
        )

        self._loaded = True
        logger.info("FunASR pipeline loaded successfully.")

    def transcribe(self, audio_path: str) -> str:
        """
        Transcribe an audio file to text.

        Args:
            audio_path: Path to the audio file (WAV/MP3/FLAC/M4A).

        Returns:
            Transcribed text string.
        """
        if not self._loaded:
            self.load()

        if not os.path.isfile(audio_path):
            raise FileNotFoundError(f"音频文件不存在: {audio_path}")

        # Convert to WAV if needed (FunASR works best with WAV)
        wav_path = self._ensure_wav(audio_path)

        try:
            logger.info(f"Transcribing: {wav_path}")

            # Run the pipeline
            result = self.pipeline.generate(input=wav_path)

            # Extract text from result
            text = self._extract_text(result)
            logger.info(f"Transcription: {len(text)} chars")
            return text

        finally:
            # Clean up temp WAV file if we created one
            if wav_path != audio_path and os.path.isfile(wav_path):
                try:
                    os.unlink(wav_path)
                except OSError:
                    pass

    def _ensure_wav(self, audio_path: str) -> str:
        """Convert audio to WAV format if needed. Returns path to WAV file."""
        ext = Path(audio_path).suffix.lower()

        if ext in (".wav",):
            return audio_path

        # Need to convert
        logger.info(f"Converting {ext} to WAV...")

        try:
            import soundfile as sf
            import librosa
        except ImportError:
            raise ImportError(
                "请安装音频处理库: pip install soundfile librosa"
            )

        # Load audio with librosa (handles MP3, FLAC, M4A, etc.)
        audio_data, sample_rate = librosa.load(audio_path, sr=16000, mono=True)

        # Save as temp WAV
        temp_wav = tempfile.mktemp(suffix=".wav", prefix="meeting_scribe_")
        sf.write(temp_wav, audio_data, sample_rate, subtype="PCM_16")

        logger.info(f"Converted to WAV: {temp_wav} ({len(audio_data)/sample_rate:.1f}s)")
        return temp_wav

    def _extract_text(self, result: list) -> str:
        """Extract text from FunASR result format."""
        if not result:
            return ""

        texts = []
        for item in result:
            if isinstance(item, dict):
                text = item.get("text", "")
                if text:
                    texts.append(text)
            elif isinstance(item, str):
                texts.append(item)

        return "\n".join(texts)
