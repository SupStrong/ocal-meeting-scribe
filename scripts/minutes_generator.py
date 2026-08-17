# -*- coding: utf-8 -*-
"""minutes_generator.py - Structured meeting minutes generator."""
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = '你是一个专业的会议纪要助手。\n你的任务是根据会议录音的转写文本，生成结构化的会议纪要。\n\n请严格按照以下格式输出：\n\n# 会议纪要\n\n**会议时间**: [从内容推断或使用当前日期]\n**参会人员**: [从内容中提取的人名，用逗号分隔]\n\n## 议题摘要\n\n1. [议题的简要描述]\n\n## 关键决策\n\n- [决策的描述]\n\n## 待办事项\n\n- [ ] [待办事项描述] - 负责人: [人名]\n\n## 其他备注\n\n[其他重要信息]\n\n注意：忠实于原始转写内容，不要编造信息。直接输出纪要内容，不要加前缀说明。'


class MinutesGenerator:
    """Generates structured meeting minutes from transcription."""

    def __init__(self, llm_engine):
        self.llm = llm_engine

    def generate(self, transcription):
        """Generate meeting minutes from transcription text."""
        if not transcription or not transcription.strip():
            return self._empty_minutes()

        max_chars = 12000
        if len(transcription) > max_chars:
            logger.warning(
                "Transcription too long (%d chars), truncating to %d",
                len(transcription), max_chars,
            )
            transcription = transcription[:max_chars] + "\n\n[... \u8f6c\u5199\u5185\u5bb9\u8fc7\u957f\uff0c\u5df2\u622a\u65ad ...]"

        current_time = datetime.now().strftime("%Y年%m月%d日 %H:%M")
        parts = [
            "以下是会议录音的转写文本",
            "（当前时间: %s）。" % current_time,
            "请根据转写内容生成结构化的会议纪要。",
            "",
            "---转写内容开始---",
            "",
            transcription,
            "",
            "---转写内容结束---",
            "",
            "请生成会议纪要：",
        ]
        user_message = chr(10).join(parts)

        logger.info("Calling LLM for minutes generation...")
        try:
            minutes = self.llm.chat(
                system_prompt=SYSTEM_PROMPT,
                user_message=user_message,
                max_new_tokens=2048,
                temperature=0.3,
            )
        except Exception as e:
            logger.error("LLM generation failed: %s", e)
            minutes = self._fallback_minutes(transcription)

        minutes = self._post_process(minutes)
        return minutes

    def _post_process(self, text):
        """Clean up and validate the generated minutes."""
        text = text.strip()
        if not text.startswith("#"):
            text = "# 会议纪要" + chr(10)*2 + text
        # Remove trailing artifacts
        for marker in [chr(60)+"|im_end|"+chr(62), chr(60)+"/|im_end|"+chr(62)]:
            idx = text.find(marker)
            if idx > 0:
                text = text[:idx].strip()
        return text

    def _empty_minutes(self):
        """Return empty minutes template."""
        return "# 会议纪要" + chr(10)*2 + "未检测到有效语音内容。"

    def _fallback_minutes(self, transcription):
        """Fallback when LLM generation fails."""
        return "# 会议转写" + chr(10)*2 + transcription.strip()
