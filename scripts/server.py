"""server.py — long-lived model server for local-meeting-scribe.

Listens on a named pipe, loads ASR + LLM models in a background thread,
keeps them resident, and serves status/request/shutdown operations.

Architecture:
  - ASR: FunASR Paraformer-zh (Chinese speech recognition)
  - LLM: Qwen2.5-7B-Instruct via OpenVINO GenAI (meeting minutes generation)
"""
import json
import os
import sys
import threading
import time
import traceback
from multiprocessing.connection import Listener
from pathlib import Path

SKILL_NAME = "local-meeting-scribe"
PIPE_ADDRESS = rf"\\.\pipe\{SKILL_NAME}"
AUTHKEY = SKILL_NAME.encode("utf-8")

# Resolve paths
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent

# Ensure scripts directory is in Python path for imports
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

# Model directories
MODELS_DIR = Path(os.environ.get(
    "OPENVINO_MODELS_DIR",
    os.path.join(os.environ.get("USERPROFILE", "."), ".openvino", "models")
))
ASR_MODEL_DIR = MODELS_DIR / "paraformer-zh"
LLM_MODEL_DIR = MODELS_DIR / "qwen2.5-7b-instruct-ov"

# Server alive timeout (shutdown after idle)
SERVER_ALIVE_TIMEOUT = 300  # seconds


def _configure_stream_encoding(stream) -> None:
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")


_configure_stream_encoding(sys.stdout)
_configure_stream_encoding(sys.stderr)


def _log(msg: str) -> None:
    """Write a timestamped log message."""
    try:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        pid = os.getpid()
        print(f"[{ts}] [server pid={pid}] {msg}", file=sys.stderr)
    except OSError:
        # stderr pipe may be closed in background process — ignore
        pass


class Server:
    def __init__(self) -> None:
        self.state = "starting"
        self.error = ""
        self.started_at = time.time()
        self.last_used_at = time.time()
        self.asr_engine = None
        self.llm_engine = None

    def init_async(self) -> None:
        """Start model initialization in a background thread."""
        threading.Thread(target=self._init, daemon=True).start()

    def _init(self) -> None:
        """Background initialization: download models, then load them."""
        try:
            # Step 1: Download / ensure models
            self.state = "downloading"
            _log("Ensuring models are available...")
            self._ensure_models()
            _log("Models ready.")

            # Step 2: Load models
            self.state = "loading"
            _log("Loading ASR engine (FunASR)...")
            from asr_engine import ASREngine
            self.asr_engine = ASREngine(model_dir=str(ASR_MODEL_DIR))
            self.asr_engine.load()
            _log("ASR engine loaded.")

            _log("Loading LLM engine (OpenVINO)...")
            from llm_engine import LLMEngine
            self.llm_engine = LLMEngine(model_dir=str(LLM_MODEL_DIR))
            self.llm_engine.load()
            _log("LLM engine loaded.")

            self.state = "running"
            _log("Server is ready to accept requests!")

        except Exception:
            self.error = traceback.format_exc()
            self.state = "error"
            _log(f"Initialization failed:\n{self.error}")

    def _ensure_models(self) -> None:
        """Ensure all required models are downloaded."""
        MODELS_DIR.mkdir(parents=True, exist_ok=True)

        # 1. ASR model — FunASR auto-downloads from ModelScope
        # We just need to ensure the directory exists; FunASR will download on first load
        _log(f"ASR model dir: {ASR_MODEL_DIR}")
        ASR_MODEL_DIR.mkdir(parents=True, exist_ok=True)

        # 2. LLM model — download and export to OpenVINO if needed
        if not (LLM_MODEL_DIR / "openvino_model.xml").exists():
            _log("LLM model not found. Downloading and exporting to OpenVINO...")
            self._download_llm_model()
        else:
            _log(f"LLM model found at: {LLM_MODEL_DIR}")

    def _download_llm_model(self) -> None:
        """Download Qwen2.5-7B-Instruct and export to OpenVINO INT8 IR format."""
        try:
            from optimum.intel import OVModelForCausalLM
            from transformers import AutoTokenizer
        except ImportError:
            raise ImportError(
                "请安装 optimum-intel: pip install optimum[openvino] transformers"
            )

        model_id = "Qwen/Qwen2.5-7B-Instruct"
        partial_dir = LLM_MODEL_DIR.parent / (LLM_MODEL_DIR.name + ".partial")

        if partial_dir.exists():
            _log(f"Found partial download at {partial_dir}, resuming...")

        _log(f"Downloading {model_id} and exporting to OpenVINO INT8...")
        _log("（首次下载约 7GB，请耐心等待或使用 --continue 恢复）")

        # Download and export in one step using optimum[openvino]
        # optimum[openvino] with export=True defaults to INT8 quantization via NNCF
        os.environ.setdefault("MODELSCOPE_CACHE", str(MODELS_DIR / "modelscope_cache"))

        tokenizer = AutoTokenizer.from_pretrained(
            model_id, trust_remote_code=True
        )

        model = OVModelForCausalLM.from_pretrained(
            model_id,
            export=True,
            trust_remote_code=True,
        )

        # Save to partial directory first
        partial_dir.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(str(partial_dir))
        tokenizer.save_pretrained(str(partial_dir))

        # ---- Critical: convert tokenizer/detokenizer for OpenVINO GenAI ----
        # openvino_genai.LLMPipeline requires openvino_tokenizer.xml + .bin
        # and openvino_detokenizer.xml + .bin alongside the main model.
        # optimum-intel only exports the main model; tokenizer conversion is separate.
        self._convert_ov_tokenizer(tokenizer, partial_dir)

        # Atomic rename: .partial -> final
        if LLM_MODEL_DIR.exists():
            import shutil
            shutil.rmtree(LLM_MODEL_DIR)
        partial_dir.rename(LLM_MODEL_DIR)

        _log(f"LLM model exported to: {LLM_MODEL_DIR}")

    def _convert_ov_tokenizer(self, hf_tokenizer, target_dir: Path) -> None:
        """Convert HuggingFace tokenizer to OpenVINO GenAI format."""
        try:
            from openvino_tokenizers import convert_tokenizer
            import openvino as ov
        except ImportError:
            _log("openvino_tokenizers not available; skipping tokenizer conversion.")
            _log("LLM engine will fall back to optimum-intel loading path.")
            return

        _log("Converting tokenizer to OpenVINO format (tokenizer + detokenizer)...")
        try:
            ov_tokenizer, ov_detokenizer = convert_tokenizer(
                hf_tokenizer, with_detokenizer=True
            )
            ov.save_model(ov_tokenizer, str(target_dir / "openvino_tokenizer.xml"))
            ov.save_model(ov_detokenizer, str(target_dir / "openvino_detokenizer.xml"))
            _log("OpenVINO tokenizer/detokenizer saved.")
        except Exception as e:
            _log(f"Tokenizer conversion failed: {e}")
            _log("LLM engine will fall back to optimum-intel loading path.")

    def handle(self, msg: dict) -> dict:
        """Handle an incoming request from the client."""
        op = msg.get("op")

        if op == "status":
            return {
                "ok": True,
                "state": self.state,
                "pid": os.getpid(),
                "uptime_s": round(time.time() - self.started_at, 1),
                "error": self.error,
            }

        if op == "request":
            if self.state != "running":
                return {"ok": False, "error": f"服务未就绪 (state={self.state})，请等待模型加载完成"}
            self.last_used_at = time.time()
            try:
                request_args = msg.get("args", {})
                if isinstance(request_args, dict):
                    result = self._process_request(request_args)
                else:
                    result = self._infer(request_args)
                return {"ok": True, "result": result}
            except Exception as exc:
                _log(f"Request failed: {exc}\n{traceback.format_exc()}")
                return {"ok": False, "error": str(exc)}

        if op == "shutdown":
            _log("Shutdown requested")
            return {"ok": True, "state": "shutting_down"}

        return {"ok": False, "error": f"unknown op: {op}"}

    def _process_request(self, args: dict) -> dict:
        """Process a meeting scribe request.

        Args:
            args: {
                "audio_path": str,
                "output_path": str (optional),
                "transcribe_only": bool (optional)
            }

        Returns:
            dict with "transcription", "minutes", "timing"
        """
        audio_path = args.get("audio_path", "")
        transcribe_only = args.get("transcribe_only", False)

        if not audio_path:
            raise ValueError("未提供音频文件路径")
        if not os.path.isfile(audio_path):
            raise FileNotFoundError(f"音频文件不存在: {audio_path}")

        timing = {}
        total_start = time.time()

        # Step 1: ASR transcription
        _log(f"Transcribing: {audio_path}")
        asr_start = time.time()
        transcription = self.asr_engine.transcribe(audio_path)
        timing["asr_seconds"] = round(time.time() - asr_start, 1)
        _log(f"Transcription done ({timing['asr_seconds']}s, {len(transcription)} chars)")

        if not transcription.strip():
            return {
                "transcription": "",
                "minutes": "# 会议纪要\n\n未检测到有效语音内容。",
                "timing": {"asr_seconds": timing["asr_seconds"], "llm_seconds": 0, "total_seconds": round(time.time() - total_start, 1)},
            }

        if transcribe_only:
            return {
                "transcription": transcription,
                "minutes": f"# 会议转写\n\n{transcription}",
                "timing": {"asr_seconds": timing["asr_seconds"], "llm_seconds": 0, "total_seconds": round(time.time() - total_start, 1)},
            }

        # Step 2: LLM meeting minutes generation
        _log("Generating meeting minutes...")
        llm_start = time.time()
        from minutes_generator import MinutesGenerator
        gen = MinutesGenerator(self.llm_engine)
        minutes = gen.generate(transcription)
        timing["llm_seconds"] = round(time.time() - llm_start, 1)
        _log(f"Minutes generated ({timing['llm_seconds']}s)")

        timing["total_seconds"] = round(time.time() - total_start, 1)

        return {
            "transcription": transcription,
            "minutes": minutes,
            "timing": timing,
        }

    def _infer(self, args: list) -> str:
        """Legacy inference handler (for list-based args from template)."""
        if not args:
            raise ValueError("用法: scripts\\run.ps1 <音频文件路径>")
        audio_path = args[0] if args else ""
        transcribe_only = "--transcribe-only" in args
        result = self._process_request({
            "audio_path": audio_path,
            "transcribe_only": transcribe_only,
        })
        return result.get("minutes", "")


def _check_idle_timeout(server: Server) -> bool:
    """Check if server should shut down due to idle timeout. Returns True if should exit."""
    if SERVER_ALIVE_TIMEOUT < 0:
        return False
    idle_time = time.time() - server.last_used_at
    if server.state == "running" and idle_time > SERVER_ALIVE_TIMEOUT:
        _log(f"Idle timeout ({idle_time:.0f}s > {SERVER_ALIVE_TIMEOUT}s), shutting down")
        return True
    return False


def main() -> int:
    _log(f"Starting server on {PIPE_ADDRESS}")

    srv = Server()
    srv.init_async()

    with Listener(PIPE_ADDRESS, authkey=AUTHKEY) as listener:
        _log("Listening for connections...")
        while True:
            # Use a timeout on accept to check idle periodically
            try:
                # Set timeout for idle check
                listener._listener._socket.settimeout(30.0)
            except Exception:
                pass

            try:
                with listener.accept() as conn:
                    msg = conn.recv()
                    resp = srv.handle(msg)
                    conn.send(resp)
                    if msg.get("op") == "shutdown":
                        return 0
            except KeyboardInterrupt:
                _log("Keyboard interrupt, shutting down")
                return 0
            except Exception as e:
                # Timeout or other accept error — check idle
                if _check_idle_timeout(srv):
                    return 0
                # If it's a real error (not timeout), log it
                if "timed out" not in str(e).lower() and "timeout" not in str(e).lower():
                    _log(f"Accept error: {e}")
                continue


if __name__ == "__main__":
    sys.exit(main())
