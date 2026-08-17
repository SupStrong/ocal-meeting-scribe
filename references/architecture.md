# Architecture Reference

## System Architecture

```
                    ┌─────────────────────────────────────────────┐
                    │              server.py (long-lived)          │
                    │                                             │
  Audio File ──────►│  ┌──────────────┐    ┌──────────────────┐  │
  (WAV/MP3/FLAC)    │  │  ASR Engine   │───►│  MinutesGenerator │  │
                    │  │ (FunASR Para) │    │ (Qwen2.5-7B OV)  │  │
                    │  └──────────────┘    └──────────────────┘  │
                    │         │                      │            │
                    │    Named Pipe: \\.\pipe\local-meeting-scribe│
                    └─────────────────────────────────────────────┘
                                          ▲
                                          │
                    ┌─────────────────────┘
                    │
              ┌─────┴──────┐
              │ client.py   │ (short-lived CLI)
              └─────────────┘
                    │
              ┌─────┴──────┐
              │  run.ps1   │ (entry point)
              └────────────┘
```

## Data Flow

1. User invokes `scripts\run.ps1 "meeting.wav"`
2. `run.ps1` resolves Python venv and launches `client.py`
3. `client.py` ensures `server.py` is running (starts if needed)
4. `client.py` waits for server state = "running" (models loaded)
5. `client.py` sends request via named pipe: `{audio_path, output_path, transcribe_only}`
6. `server.py` routes to ASR engine for transcription
7. `server.py` routes transcription to MinutesGenerator (LLM)
8. `server.py` returns structured result via named pipe
9. `client.py` prints result or saves to file

## Model Pipeline

### ASR: FunASR Paraformer-zh
- Model: `iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404`
- VAD: `iic/speech_fsmn_vad_zh-cn-16k-common-pytorch`
- Punctuation: `iic/punc_ct-transformer_zh-cn-common-vocab272727-pytorch`
- Device: CPU (FunASR does not benefit from GPU acceleration)
- Auto-downloaded from ModelScope on first use (~1GB total)

### LLM: Qwen2.5-7B-Instruct (OpenVINO)
- Base model: `Qwen/Qwen2.5-7B-Instruct`
- Format: OpenVINO IR (INT4 quantized via NNCF)
- Device: GPU > NPU > CPU (auto-detected)
- Memory: ~7GB (INT4) or ~14GB (FP16)
- Exported via `optimum-intel` on first use

## Named Pipe Protocol

- Address: `\\.\pipe\local-meeting-scribe`
- Auth key: `b"local-meeting-scribe"`
- Transport: Python `multiprocessing.connection`
- One request per connection (send -> recv -> close)

### Operations

| Op | Request | Reply |
|----|---------|-------|
| status | `{"op":"status"}` | `{"ok":true,"state":"running","pid":...,"uptime_s":...}` |
| request | `{"op":"request","args":{...}}` | `{"ok":true,"result":{...}}` |
| shutdown | `{"op":"shutdown"}` | `{"ok":true,"state":"shutting_down"}` |

## Server State Machine

```
starting -> downloading -> loading -> running
                                    |
                       shutdown -> exit

Any exception -> error (with traceback)
```
