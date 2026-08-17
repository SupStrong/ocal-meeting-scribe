"""client.py — short-lived CLI client for local-meeting-scribe.

Ensures the server is running, talks to it over a named pipe, prints the
result (meeting minutes or transcription).
"""
import json
import os
import subprocess
import sys
import time
from multiprocessing.connection import Client
from pathlib import Path

SKILL_NAME = "local-meeting-scribe"
PIPE_ADDRESS = rf"\\.\pipe\{SKILL_NAME}"
AUTHKEY = SKILL_NAME.encode("utf-8")

DOWNLOAD_WAIT_TIMEOUT = 8 * 60  # seconds before saving pending-request
ERROR_RETRY_MAX = 3

# Resolve paths
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
PENDING_FILE = Path(os.environ.get(
    "OPENVINO_BASE_DIR",
    os.path.join(os.environ.get("USERPROFILE", "."), ".openvino")
)) / f"{SKILL_NAME}-pending-request.json"


def _configure_stream_encoding(stream) -> None:
    reconfigure = getattr(stream, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(encoding="utf-8")


_configure_stream_encoding(sys.stdout)
_configure_stream_encoding(sys.stderr)


def _log(msg: str) -> None:
    """Write a timestamped log message."""
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    pid = os.getpid()
    print(f"[{ts}] [client pid={pid}] {msg}", file=sys.stderr)


def _send(payload: dict) -> dict:
    """Send a payload to the server and receive the response."""
    with Client(PIPE_ADDRESS, authkey=AUTHKEY) as conn:
        conn.send(payload)
        return conn.recv()


def _ensure_server() -> None:
    """Start the server if not already running (standalone mode)."""
    # Check if server is already running by querying status
    try:
        st = _send({"op": "status"})
        if st.get("ok"):
            _log(f"Server already running (state={st.get('state')})")
            return
    except Exception:
        pass

    # Server not running — start it
    _log("Starting server...")
    server_script = str(SCRIPT_DIR / "server.py")

    # Find python executable
    python_exe = sys.executable  # Use same python that runs client

    # Start server as a background process
    proc = subprocess.Popen(
        [python_exe, server_script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    _log(f"Server process started (pid={proc.pid})")

    # Wait briefly for the pipe to appear
    time.sleep(2.0)


def _wait_ready() -> None:
    """Wait for the server to finish loading models."""
    deadline = time.time() + DOWNLOAD_WAIT_TIMEOUT
    last_state = "unknown"

    while time.time() < deadline:
        try:
            st = _send({"op": "status"})
        except Exception:
            time.sleep(1.0)
            continue

        if not st.get("ok"):
            time.sleep(1.0)
            continue

        state = st.get("state", "unknown")
        if state != last_state:
            _log(f"Server state: {state}")
            last_state = state

        if state == "running":
            _log("Server is ready!")
            return

        if state == "error":
            error_msg = st.get("error", "unknown error")
            print(f"服务初始化失败: {error_msg}", file=sys.stderr)
            sys.exit(1)

        time.sleep(1.0)

    # Timed out — save pending request and ask for --continue
    _log("Download timeout reached")
    print("模型正在下载, 请用命令 'scripts\\run.ps1 --continue' 继续运行")
    sys.exit(3)


def _save_pending_request(args: list) -> None:
    """Save the current request for --continue resume."""
    PENDING_FILE.parent.mkdir(parents=True, exist_ok=True)
    pending = {"args": args, "saved_at": time.time()}
    with open(PENDING_FILE, "w", encoding="utf-8") as f:
        json.dump(pending, f, ensure_ascii=False)
    _log(f"Pending request saved to {PENDING_FILE}")


def _load_pending_request() -> list:
    """Load a pending request for --continue resume."""
    if PENDING_FILE.exists():
        with open(PENDING_FILE, "r", encoding="utf-8") as f:
            pending = json.load(f)
        PENDING_FILE.unlink()
        return pending.get("args", [])
    return []


def _parse_args(argv: list) -> dict:
    """Parse command-line arguments into a request dict."""
    if not argv:
        print("用法: scripts\\run.ps1 <音频文件路径> [--output <输出路径>] [--transcribe-only]")
        print("")
        print("示例:")
        print('  scripts\\run.ps1 "meeting.wav"')
        print('  scripts\\run.ps1 "meeting.mp3" --output "minutes.md"')
        print('  scripts\\run.ps1 "meeting.wav" --transcribe-only')
        sys.exit(1)

    audio_path = ""
    output_path = ""
    transcribe_only = False

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--output" and i + 1 < len(argv):
            output_path = argv[i + 1]
            i += 2
        elif arg == "--transcribe-only":
            transcribe_only = True
            i += 1
        elif arg == "--continue":
            # Handled separately
            i += 1
        elif not audio_path:
            audio_path = arg
            i += 1
        else:
            print(f"未知参数: {arg}")
            sys.exit(1)

    # Validate audio file
    if audio_path and not os.path.isfile(audio_path):
        print(f"错误: 音频文件不存在: {audio_path}")
        sys.exit(1)

    return {
        "audio_path": audio_path,
        "output_path": output_path,
        "transcribe_only": transcribe_only,
    }


def main(argv: list) -> int:
    # Handle --continue
    if "--continue" in argv:
        argv = _load_pending_request()
        if not argv:
            print("没有待恢复的请求。请重新运行: scripts\\run.ps1 <音频文件>")
            return 1
        _log(f"Resuming pending request: {argv}")

    request = _parse_args(argv)

    # Start server if needed
    retry = 0
    while retry < ERROR_RETRY_MAX:
        try:
            _ensure_server()
            _wait_ready()
            break
        except SystemExit as e:
            if e.code == 3:
                # Download timeout — save pending and exit
                _save_pending_request(argv)
                return 3
            raise
        except Exception as e:
            retry += 1
            _log(f"Connection error (retry {retry}/{ERROR_RETRY_MAX}): {e}")
            if retry >= ERROR_RETRY_MAX:
                print(f"错误: 无法连接到服务端: {e}")
                return 2
            time.sleep(2.0)

    # Send request
    try:
        resp = _send({"op": "request", "args": request})
    except Exception as e:
        print(f"错误: 通信失败: {e}")
        return 2

    if not resp.get("ok"):
        print(f"错误: {resp.get('error')}")
        return 1

    result = resp.get("result", {})

    # Output result
    if isinstance(result, str):
        print(result)
    elif isinstance(result, dict):
        # Save to file if output path specified
        output_path = request.get("output_path", "")
        content = result.get("minutes", result.get("transcription", ""))

        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(content)
            print(f"会议纪要已保存到: {output_path}")
        else:
            print(content)

        # Print timing info
        timing = result.get("timing", {})
        if timing:
            print(f"\n--- 处理耗时 ---")
            print(f"语音转写: {timing.get('asr_seconds', 0):.1f}秒")
            print(f"纪要生成: {timing.get('llm_seconds', 0):.1f}秒")
            print(f"总计: {timing.get('total_seconds', 0):.1f}秒")
    else:
        print(str(result))

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
