"""agent_tool.py — Agent 工具注册入口

本模块将 local-meeting-scribe 注册为一个可被 AI Agent 直接调用的工具。
使用标准 function-calling JSON Schema，兼容 Trae / LangChain / Anthropic / OpenAI 等主流 Agent 框架。

用法 (Agent function call):
    tool_name: "generate_meeting_minutes"
    arguments: {"audio_file": "path/to/recording.mp3", "transcribe_only": false}
"""
import os
import sys
import time
import json
import traceback
from pathlib import Path

# ---- Tool Schema (供 Agent 发现) ----
# 主流 Agent 框架通过这个 schema 知道这个工具能做什么、参数是什么
TOOL_SCHEMA = {
    "name": "generate_meeting_minutes",
    "description": "将会议录音转写为文字，并使用本地 OpenVINO 加速的 Qwen2.5 大模型生成结构化会议纪要。"
                   "支持中文，输出包含议题摘要、关键决策、待办事项等。所有处理在本地完成，不上云。",
    "parameters": {
        "type": "object",
        "properties": {
            "audio_file": {
                "type": "string",
                "description": "会议录音文件的绝对路径。支持 WAV / MP3 / FLAC / M4A 格式。"
            },
            "output_path": {
                "type": "string",
                "description": "可选。会议纪要保存到的文件路径（.md 推荐）。不填则只在返回值中返回。"
            },
            "transcribe_only": {
                "type": "boolean",
                "description": "可选。为 true 时仅做语音转写，不调用 LLM 生成纪要。默认 false。",
                "default": False
            }
        },
        "required": ["audio_file"]
    }
}

# ---- 环境准备 ----
os.environ.setdefault("OPENVINO_MODELS_DIR", r"D:\ai-models")
MODELS_DIR = Path(os.environ["OPENVINO_MODELS_DIR"])
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))


def list_tools():
    """返回所有已注册工具的列表（供 Agent 框架发现）。"""
    return [TOOL_SCHEMA]


def generate_meeting_minutes(audio_file: str, output_path: str = "",
                              transcribe_only: bool = False) -> dict:
    """将会议录音转写并生成本地化会议纪要（核心工具函数）。

    Args:
        audio_file: 会议录音文件路径（WAV/MP3/FLAC/M4A）
        output_path: 可选，纪要保存路径
        transcribe_only: True 时仅转写不生成纪要

    Returns:
        dict: {"ok": True, "result": {...}} 或 {"ok": False, "error": "..."}
    """
    t0 = time.time()

    # 参数校验
    if not audio_file or not os.path.isfile(audio_file):
        return {"ok": False, "error": f"录音文件不存在: {audio_file}"}

    try:
        # ---- Step 1: ASR (FunASR) ----
        from asr_engine import ASREngine
        asr = ASREngine(model_dir=str(MODELS_DIR / "paraformer-zh"))
        asr.load()
        transcript = asr.transcribe(audio_file)
        asr_seconds = round(time.time() - t0, 1)

        if transcribe_only:
            return {
                "ok": True,
                "result": {
                    "transcription": transcript,
                    "minutes": "",
                    "timing": {
                        "asr_seconds": asr_seconds,
                        "llm_seconds": 0,
                        "total_seconds": asr_seconds,
                    },
                    "mode": "transcribe_only",
                }
            }

        # ---- Step 2: LLM (OpenVINO + Qwen2.5-7B INT8) ----
        t1 = time.time()
        from llm_engine import LLMEngine
        llm = LLMEngine(model_dir=str(MODELS_DIR / "qwen2.5-7b-instruct-ov"))
        llm.load()

        from minutes_generator import MinutesGenerator
        gen = MinutesGenerator(llm)
        minutes = gen.generate(transcript)
        llm_seconds = round(time.time() - t1, 1)

        # ---- Step 3: 保存 ----
        if output_path:
            out_dir = Path(output_path).parent
            out_dir.mkdir(parents=True, exist_ok=True)
            Path(output_path).write_text(minutes, encoding="utf-8")

        return {
            "ok": True,
            "result": {
                "transcription": transcript,
                "minutes": minutes,
                "timing": {
                    "asr_seconds": asr_seconds,
                    "llm_seconds": llm_seconds,
                    "total_seconds": round(time.time() - t0, 1),
                },
                "device": llm.device,
                "output_path": output_path or "",
            }
        }

    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "traceback": traceback.format_exc(),
        }


# ---- Agent 框架标准入口 ----
# 当 Agent 通过 function call 调用时，会执行这个入口
if __name__ == "__main__":
    # 两种调用方式：
    # 1. 命令行: python agent_tool.py <audio_file> [--transcribe-only] [--output path]
    # 2. JSON-RPC: python agent_tool.py --json '{"audio_file": "..."}'

    if "--json" in sys.argv:
        # JSON 模式（Agent function call 标准入口）
        idx = sys.argv.index("--json")
        args = json.loads(sys.argv[idx + 1])
        result = generate_meeting_minutes(**args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif len(sys.argv) >= 2:
        # 命令行模式（人类调试用）
        audio = sys.argv[1]
        out = ""
        only_transcribe = "--transcribe-only" in sys.argv
        if "--output" in sys.argv:
            out = sys.argv[sys.argv.index("--output") + 1]
        result = generate_meeting_minutes(
            audio_file=audio, output_path=out, transcribe_only=only_transcribe
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        # 打印工具 schema（Agent 发现工具时会读）
        print(json.dumps({"tools": [TOOL_SCHEMA]}, ensure_ascii=False, indent=2))
