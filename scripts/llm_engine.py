"""llm_engine.py — OpenVINO-accelerated LLM inference engine.

Uses Qwen2.5-7B-Instruct exported to OpenVINO IR format for meeting
minutes generation. Supports GPU/NPU acceleration via OpenVINO.
"""
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)


class LLMEngine:
    """OpenVINO-accelerated LLM engine for text generation."""

    def __init__(self, model_dir: str = ""):
        """
        Initialize LLM engine.

        Args:
            model_dir: Directory containing the OpenVINO IR model files
                       (openvino_model.xml + openvino_model.bin + tokenizer).
        """
        self.model_dir = model_dir
        self.ov_model = None
        self.tokenizer = None
        self.device = "CPU"
        self._loaded = False

    def load(self) -> None:
        """Load the OpenVINO model and tokenizer."""
        if self._loaded:
            return

        if not self.model_dir or not os.path.isdir(self.model_dir):
            raise FileNotFoundError(
                f"LLM 模型目录不存在: {self.model_dir}\n"
                f"请确保模型已下载（首次运行会自动下载）"
            )

        # Detect best available device
        self.device = self._pick_device()
        logger.info(f"Using device: {self.device}")

        try:
            self._load_openvino_genai()
        except ImportError:
            logger.warning("openvino-genai not available, trying optimum-intel...")
            self._load_optimum_intel()

        self._loaded = True
        logger.info(f"LLM engine loaded on {self.device}")

    def _load_openvino_genai(self) -> None:
        """Load model using OpenVINO GenAI API (recommended)."""
        import openvino_genai as ov_genai

        logger.info(f"Loading model via OpenVINO GenAI from {self.model_dir}...")

        # Load pipeline
        pipe = ov_genai.LLMPipeline(self.model_dir, self.device.upper())
        self.ov_model = pipe

        # Load tokenizer separately for chat template
        import openvino_tokenizers  # noqa: F401 — registers OV tokenizer extensions
        self.tokenizer = None  # GenAI handles tokenization internally

        logger.info("OpenVINO GenAI pipeline loaded.")

    def _load_optimum_intel(self) -> None:
        """Load model using optimum-intel (fallback)."""
        from optimum.intel import OVModelForCausalLM
        from transformers import AutoTokenizer

        logger.info(f"Loading model via optimum-intel from {self.model_dir}...")

        self.ov_model = OVModelForCausalLM.from_pretrained(
            self.model_dir,
            trust_remote_code=True,
        )
        self.ov_model.to(self.device.upper())

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_dir,
            trust_remote_code=True,
        )

        logger.info("optimum-intel model loaded.")

    def generate(
        self,
        prompt: str,
        max_new_tokens: int = 2048,
        temperature: float = 0.3,
        top_p: float = 0.9,
        repetition_penalty: float = 1.1,
    ) -> str:
        """
        Generate text from a prompt.

        Args:
            prompt: Input prompt (can include chat template formatting).
            max_new_tokens: Maximum number of tokens to generate.
            temperature: Sampling temperature (lower = more deterministic).
            top_p: Top-p (nucleus) sampling.
            repetition_penalty: Penalty for repeating tokens.

        Returns:
            Generated text string.
        """
        if not self._loaded:
            self.load()

        try:
            import openvino_genai as ov_genai

            # OpenVINO GenAI API
            config = ov_genai.GenerationConfig()
            config.max_new_tokens = max_new_tokens
            config.temperature = temperature
            config.top_p = top_p
            config.repetition_penalty = repetition_penalty
            config.do_sample = temperature > 0.0

            result = self.ov_model.generate(prompt, config)
            return result if isinstance(result, str) else str(result)

        except (ImportError, AttributeError):
            # Fallback to optimum-intel API
            return self._generate_optimum(
                prompt, max_new_tokens, temperature, top_p, repetition_penalty
            )

    def _generate_optimum(
        self,
        prompt: str,
        max_new_tokens: int,
        temperature: float,
        top_p: float,
        repetition_penalty: float,
    ) -> str:
        """Generate using optimum-intel API."""
        import torch

        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=4096,
        )

        with torch.no_grad():
            outputs = self.ov_model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                temperature=temperature,
                top_p=top_p,
                repetition_penalty=repetition_penalty,
                do_sample=temperature > 0.0,
                pad_token_id=self.tokenizer.pad_token_id or self.tokenizer.eos_token_id,
            )

        # Decode only the generated portion
        input_len = inputs["input_ids"].shape[1]
        generated_ids = outputs[0][input_len:]
        text = self.tokenizer.decode(generated_ids, skip_special_tokens=True)
        return text.strip()

    def chat(
        self,
        system_prompt: str,
        user_message: str,
        max_new_tokens: int = 2048,
        temperature: float = 0.3,
    ) -> str:
        """
        Chat-style generation with system + user messages.

        Formats using Qwen2.5 chat template and generates a response.

        Args:
            system_prompt: System message content.
            user_message: User message content.
            max_new_tokens: Maximum tokens to generate.
            temperature: Sampling temperature.

        Returns:
            Assistant's response text.
        """
        # Build Qwen2.5 chat template manually (works with both GenAI and optimum)
        prompt = (
            f"<|im_start|>system\n{system_prompt}<|im_end|>\n"
            f"<|im_start|>user\n{user_message}<|im_end|>\n"
            f"<|im_start|>assistant\n"
        )

        response = self.generate(
            prompt,
            max_new_tokens=max_new_tokens,
            temperature=temperature,
        )

        # Clean up: stop at end token
        for stop_token in ["<|im_end|>", "<|endoftext|>"]:
            if stop_token in response:
                response = response[:response.index(stop_token)]

        return response.strip()

    def _pick_device(self) -> str:
        """Select the best available OpenVINO device (GPU > NPU > CPU)."""
        try:
            import openvino as ov

            core = ov.Core()
            available = core.available_devices
            logger.info(f"Available OpenVINO devices: {available}")

            # Priority: GPU > NPU > CPU
            for dev in available:
                if "GPU" in dev.upper():
                    return "GPU"
            for dev in available:
                if "NPU" in dev.upper():
                    return "NPU"
            return "CPU"

        except Exception as e:
            logger.warning(f"Device detection failed: {e}, falling back to CPU")
            return "CPU"
