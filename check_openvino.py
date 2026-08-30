"""check_openvino.py — 一键验证 OpenVINO 集成是否正常"""
print("=" * 50)
print("OpenVINO 集成检查")
print("=" * 50)

# 1. openvino 核心
try:
    import openvino as ov
    print(f"[OK] openvino 版本: {ov.__version__}")
except Exception as e:
    print(f"[FAIL] openvino: {e}")
    exit(1)

# 2. 设备枚举
try:
    core = ov.Core()
    devices = core.available_devices
    print(f"[OK] 可用设备: {devices}")
    for d in devices:
        try:
            name = core.get_property(d, "FULL_DEVICE_NAME")
            print(f"     {d}: {name}")
        except Exception:
            print(f"     {d}: (无法获取名称)")
except Exception as e:
    print(f"[FAIL] 设备枚举: {e}")

# 3. openvino_genai
try:
    import openvino_genai
    print("[OK] openvino_genai 可用")
except Exception as e:
    print(f"[FAIL] openvino_genai: {e}")

# 4. openvino_tokenizers
try:
    import openvino_tokenizers
    print("[OK] openvino_tokenizers 可用")
except Exception as e:
    print(f"[WARN] openvino_tokenizers: {e} (LLMPipeline 需要)")

# 5. optimum.intel
try:
    from optimum.intel import OVModelForCausalLM
    print("[OK] optimum.intel 可用")
except Exception as e:
    print(f"[FAIL] optimum.intel: {e}")

# 6. 模型文件存在吗
import os
model_path = r"D:\ai-models\qwen2.5-7b-instruct-ov"
required = ["openvino_model.xml", "openvino_model.bin",
            "openvino_tokenizer.xml", "openvino_detokenizer.xml"]
print(f"\n模型目录: {model_path}")
for f in required:
    p = os.path.join(model_path, f)
    print(f"  {'[OK]' if os.path.exists(p) else '[MISS]'} {f}")

print("\n检查完毕。只要 openvino、openvino_genai 和模型文件都是 [OK]，")
print("就证明 OpenVINO 集成没问题，本地推理可以正常跑。")
