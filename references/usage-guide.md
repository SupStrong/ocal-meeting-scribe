# Usage Guide

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the Skill

```powershell
# Basic usage - generate meeting minutes from audio
scripts\run.ps1 "meeting.wav"

# Specify output file
scripts\run.ps1 "meeting.mp3" --output "C:\docs\minutes.md"

# Transcription only (no LLM processing)
scripts\run.ps1 "meeting.wav" --transcribe-only
```

### 3. First Run

On first run, the skill will:
1. Download FunASR models (~1GB) from ModelScope
2. Download and export Qwen2.5-7B to OpenVINO format (~7GB)
3. This may take 10-30 minutes depending on network speed

If the download times out, use `--continue` to resume:
```powershell
scripts\run.ps1 --continue
```

## Supported Audio Formats

- WAV (recommended)
- MP3
- FLAC
- M4A

Audio is automatically converted to 16kHz mono WAV for ASR processing.

## Output Format

The generated meeting minutes follow this structure:

```markdown
# 会议纪要

**会议时间**: 2026年08月15日 14:00
**参会人员**: 张三, 李四, 王五

## 议题摘要

1. 项目进度汇报
2. 下阶段计划讨论

## 关键决策

- 决定采用方案A进行开发
- 截止日期延长至下周五

## 待办事项

- [ ] 完成需求文档 - 负责人: 张三
- [ ] 准备测试环境 - 负责人: 李四

## 其他备注

下次会议定于下周一上午10点
```

## Troubleshooting

### Model download fails
- Check internet connection
- Try setting ModelScope mirror: `set MODELSCOPE_CACHE=C:\models`
- Use `--continue` to resume interrupted downloads

### Out of memory
- Ensure at least 12GB RAM available
- Close other applications
- The skill declares `mem_need_gb: 12.0` in info.json

### No speech detected
- Check audio file is not empty/corrupt
- Ensure audio contains Chinese (Mandarin) speech
- Try `--transcribe-only` to see raw transcription

### Slow processing
- GPU acceleration requires OpenVINO-compatible Intel GPU
- Check device selection in logs (GPU > NPU > CPU)
- Long audio files (>30 min) will take longer
