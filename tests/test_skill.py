# -*- coding: utf-8 -*-
"""test_skill.py - End-to-end test for local-meeting-scribe."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent / "scripts"


def test_syntax():
    """Verify all Python files have valid syntax."""
    scripts = ["client.py", "server.py", "asr_engine.py", "llm_engine.py", "minutes_generator.py"]
    for name in scripts:
        path = SCRIPT_DIR / name
        result = subprocess.run(
            [sys.executable, "-m", "py_compile", str(path)],
            capture_output=True, text=True,
        )
        assert result.returncode == 0, f"Syntax error in {name}: {result.stderr}"
        print(f"  [OK] {name}")
    print("All syntax checks passed.")


def test_imports():
    """Verify all modules can be imported."""
    sys.path.insert(0, str(SCRIPT_DIR))
    try:
        from asr_engine import ASREngine
        print("  [OK] asr_engine.ASREngine")
        from llm_engine import LLMEngine
        print("  [OK] llm_engine.LLMEngine")
        from minutes_generator import MinutesGenerator
        print("  [OK] minutes_generator.MinutesGenerator")
        print("All imports passed.")
    finally:
        sys.path.pop(0)


def test_minutes_generator_empty():
    """Test MinutesGenerator with empty input."""
    sys.path.insert(0, str(SCRIPT_DIR))
    try:
        from minutes_generator import MinutesGenerator

        class MockLLM:
            def chat(self, **kwargs):
                return ""

        gen = MinutesGenerator(MockLLM())
        result = gen.generate("")
        assert "未检测到" in result or "会议纪要" in result
        print("  [OK] Empty input handled correctly")

        result2 = gen.generate("  ")
        assert "未检测到" in result2 or "会议纪要" in result2
        print("  [OK] Whitespace input handled correctly")
    finally:
        sys.path.pop(0)


def test_minutes_generator_with_text():
    """Test MinutesGenerator with mock LLM."""
    sys.path.insert(0, str(SCRIPT_DIR))
    try:
        from minutes_generator import MinutesGenerator

        class MockLLM:
            def chat(self, system_prompt, user_message, max_new_tokens, temperature):
                return "# 会议纪要" + chr(10)*2 + "## 议题摘要" + chr(10) + "1. 测试议题"

        gen = MinutesGenerator(MockLLM())
        result = gen.generate("今天开了一个会议，讨论了项目进度。")
        assert "会议纪要" in result
        assert "测试议题" in result
        print("  [OK] Mock LLM generation works")
    finally:
        sys.path.pop(0)


def test_client_parse_args():
    """Test client argument parsing."""
    sys.path.insert(0, str(SCRIPT_DIR))
    try:
        from client import _parse_args

        # Test basic audio path
        # Create a temp file for testing
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp = f.name
        try:
            result = _parse_args([tmp])
            assert result["audio_path"] == tmp
            assert result["transcribe_only"] is False
            print("  [OK] Basic audio path parsing")

            result2 = _parse_args([tmp, "--transcribe-only"])
            assert result2["transcribe_only"] is True
            print("  [OK] --transcribe-only flag")
        finally:
            os.unlink(tmp)
    finally:
        sys.path.pop(0)


if __name__ == "__main__":
    print("=== local-meeting-scribe tests ===")
    print()
    print("[1/5] Syntax check...")
    test_syntax()
    print()
    print("[2/5] Import check...")
    test_imports()
    print()
    print("[3/5] MinutesGenerator empty input...")
    test_minutes_generator_empty()
    print()
    print("[4/5] MinutesGenerator with mock LLM...")
    test_minutes_generator_with_text()
    print()
    print("[5/5] Client argument parsing...")
    test_client_parse_args()
    print()
    print("=== ALL TESTS PASSED ===")
