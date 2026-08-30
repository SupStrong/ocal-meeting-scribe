"""test_direct.py — 直接跑，跳过 Named Pipe，实时打印进度。

用法:
    & "D:\ai-skill-project\local-meeting-scribe\venv\Scripts\python.exe" test_direct.py demo\video.mp3

所有输出（含崩溃堆栈）会同时写到 logs/run.log
生成的纪要会存到 outputs/ 目录
"""
import os
import sys
import time
import traceback
import logging
from datetime import datetime
from pathlib import Path

# Set model paths BEFORE any imports
os.environ.setdefault("OPENVINO_MODELS_DIR", r"D:\ai-models")
MODELS_DIR = Path(os.environ["OPENVINO_MODELS_DIR"])
ASR_MODEL_DIR = MODELS_DIR / "paraformer-zh"
LLM_MODEL_DIR = MODELS_DIR / "qwen2.5-7b-instruct-ov"

# Output directories
PROJECT_DIR = Path(__file__).resolve().parent
LOG_DIR = PROJECT_DIR / "logs"
OUTPUT_DIR = PROJECT_DIR / "outputs"
LOG_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# Setup logging to file + console
log_file = LOG_DIR / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("scribe")

# Ensure scripts/ is on path
SCRIPT_DIR = Path(__file__).resolve().parent / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))


def main():
    if len(sys.argv) < 2:
        print("用法: python test_direct.py <音频文件>")
        sys.exit(1)

    audio = sys.argv[1]
    transcribe_only = "--transcribe-only" in sys.argv

    if not os.path.isfile(audio):
        log.error(f"音频不存在: {audio}")
        sys.exit(1)

    log.info("=" * 60)
    log.info(f"音频文件: {audio}")
    log.info(f"模型目录: {MODELS_DIR}")
    log.info(f"日志文件: {log_file}")
    log.info("=" * 60)

    try:
        # ---- Step 1: ASR ----
        t0 = time.time()
        log.info("[1/3] 加载 ASR 引擎 (FunASR)...")
        from asr_engine import ASREngine
        asr = ASREngine(model_dir=str(ASR_MODEL_DIR))
        asr.load()
        log.info(f"ASR 加载完成 ({time.time() - t0:.1f}s)")

        log.info("[2/3] 语音转写中...")
        t1 = time.time()
        transcript = asr.transcribe(audio)
        log.info(f"转写完成 ({time.time() - t1:.1f}s, {len(transcript)} 字符)")
        log.info(f"转写预览: {transcript[:300]}...")

        # Save transcript
        transcript_file = OUTPUT_DIR / "transcript.txt"
        transcript_file.write_text(transcript, encoding="utf-8")
        log.info(f"转写结果已保存: {transcript_file}")

        if transcribe_only:
            log.info("[仅转写模式，跳过纪要生成]")
            return

        # ---- Step 2: LLM ----
        log.info("[3/3] 加载 LLM 引擎 (OpenVINO + Qwen2.5-7B INT8)...")
        log.info("(7GB 模型首次加载约 2-3 分钟，CPU 模式)")
        t2 = time.time()

        try:
            from llm_engine import LLMEngine
            llm = LLMEngine(model_dir=str(LLM_MODEL_DIR))
            llm.load()
            log.info(f"LLM 加载完成 ({time.time() - t2:.1f}s, 设备: {llm.device})")
        except Exception as e:
            log.error(f"LLM 加载失败: {e}")
            log.error(traceback.format_exc())
            # 即使 LLM 崩了也保存转写结果，方便排查
            log.info(f"转写结果已保存在: {transcript_file}")
            log.info(f"完整日志: {log_file}")
            sys.exit(1)

        log.info("正在生成会议纪要...")
        t3 = time.time()
        from minutes_generator import MinutesGenerator
        gen = MinutesGenerator(llm)
        minutes = gen.generate(transcript)
        log.info(f"纪要生成完成 ({time.time() - t3:.1f}s)")

        # ---- 打印并保存结果 ----
        log.info("=" * 60)
        log.info("会议纪要")
        log.info("=" * 60)
        log.info("\n" + minutes)

        minutes_file = OUTPUT_DIR / "minutes.md"
        minutes_file.write_text(minutes, encoding="utf-8")
        log.info(f"纪要已保存: {minutes_file}")

        total = time.time() - t0
        log.info(f"总耗时: {total:.1f}s")
        log.info("全部完成!")

    except Exception as e:
        log.error(f"运行出错: {e}")
        log.error(traceback.format_exc())
        log.info(f"完整日志: {log_file}")
        sys.exit(1)


if __name__ == "__main__":
    main()
