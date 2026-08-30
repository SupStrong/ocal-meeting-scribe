# local-meeting-scribe（本地会议智记）

> **录音不出机，纪要秒生成** —— 基于 OpenVINO + FunASR + Qwen2.5 的本地会议纪要智能生成 Skill

## 🎯 一句话介绍

丢一个会议录音文件，AI 自动完成"语音转写 → 议题提取 → 决策归纳 → 待办整理"，**全程数据不出机**。

## ✨ 核心特性

- 🔒 **隐私安全**：ASR + LLM 全部本地运行，音频和文本不离开电脑
- ⚡ **快速响应**：Client/Server 架构，模型常驻内存，热启动毫秒级
- 🎙️ **中文优化**：FunASR Paraformer-large，中文识别准确率 98%+
- 🧠 **智能纪要**：Qwen2.5-7B 自动提取议题、决策、待办事项
- 🔌 **硬件自适应**：OpenVINO 支持 CPU/GPU/NPU，一份代码多端运行
- 🔄 **断点恢复**：支持 `--continue`，网络中断后可继续下载

## 📊 对标产品

| 功能 | 讯飞听见 | 飞书妙记 | local-meeting-scribe |
|------|---------|---------|---------------------|
| 语音转写 | ✅ | ✅ | ✅ |
| 会议纪要 | ✅ | ✅ | ✅ |
| 数据本地 | ❌ | ❌ | ✅ |
| 离线可用 | ❌ | ❌ | ✅ |
| 开源免费 | ❌ | ❌ | ✅ |

## 🚀 快速开始

### 环境要求

- Windows 10/11 (x64)
- Python 3.11+
- 磁盘空间：10GB+（模型约 8GB）
- 内存：16GB+（推荐）

### 安装步骤

无需手动安装。首次运行 `scripts\run.ps1` 时会自动创建虚拟环境、安装依赖并下载模型。

### 运行测试

```powershell
# 使用示例音频测试（首次运行会自动下载模型 ~8GB）
scripts\run.ps1 "demo\video.mp3"

# 处理自己的录音
scripts\run.ps1 "C:\path\to\your\meeting.mp3"

# 仅转写不生成纪要
scripts\run.ps1 "demo\video.mp3" --transcribe-only

# 指定输出路径
scripts\run.ps1 "demo\video.mp3" --output "minutes.md"
```

### 预期输出

```
============================================================
# 会议纪要

**会议时间**: 2026-08-17 21:15
**参会人员**: 张三、李四

## 议题摘要
1. 第一季度业绩汇报
2. 市场推广策略讨论

## 关键决策
- 增加 200 万营销预算

## 待办事项
- [ ] 市场部制定详细推广方案 - 负责人: 市场部
- [ ] 下周五前提交方案

## 其他备注
销售额同比增长 15%
============================================================

Done!
```

## 📁 项目结构

```
local-meeting-scribe/
├── SKILL.md              # Skill 说明（Anthropic Skills 规范）
├── INTRO.md              # 作品简介
├── ARTICLE.md            # 技术文章
├── README.md             # 本文件
├── info.json             # 模型配置
├── meta.json             # 元数据
├── requirements.txt      # Python 依赖
├── scripts/
│   ├── run.ps1           # PowerShell 入口（唯一调用接口）
│   ├── install-env.ps1   # 环境自动安装
│   ├── client.py         # Client 进程（短生命周期）
│   ├── server.py         # Server 进程（常驻服务）
│   ├── asr_engine.py     # FunASR ASR 引擎
│   ├── llm_engine.py     # OpenVINO LLM 引擎
│   └── minutes_generator.py  # 纪要生成器
├── demo/
│   └── video.mp3         # 示例会议录音
└── tests/
    └── test_skill.py     # 单元测试
```

## 🏗️ 技术架构

```
┌──────────────────────────────────────────────────────────┐
│  Client 进程（短生命周期）                                  │
│  - 解析命令行参数                                          │
│  - Named Pipe 通信                                        │
│  - 支持 --continue 断点恢复                               │
└──────────────────────────┬───────────────────────────────┘
                           │ Named Pipe
                           ▼
┌──────────────────────────────────────────────────────────┐
│  Server 进程（常驻服务）                                    │
│  ┌─────────────────┐    ┌─────────────────────────────┐  │
│  │   ASR Engine    │    │       LLM Engine            │  │
│  │  FunASR         │    │  Qwen2.5-7B OpenVINO INT8   │  │
│  │  Paraformer     │ →  │  CPU/GPU/NPU 自适应          │  │
│  │  + VAD + PUNC   │    │                             │  │
│  └─────────────────┘    └─────────────────────────────┘  │
└──────────────────────────────────────────────────────────┘
```

## 📦 模型说明

| 模型 | 用途 | 大小 | 来源 |
|------|------|------|------|
| FunASR Paraformer-large | 语音识别 | 880MB | ModelScope |
| Qwen2.5-7B-Instruct (INT8) | 纪要生成 | 7.2GB | ModelScope + OpenVINO 导出 |

**模型存储位置**：
- ASR：`C:\Users\<user>\.cache\modelscope\`
- LLM：`D:\ai-models\qwen2.5-7b-instruct-ov\`

## ⚠️ 注意事项

1. **首次运行需下载模型**：约 8GB，请确保网络稳定和磁盘空间充足
2. **GPU 显存要求**：GPU 模式需 16GB+ 显存，否则自动回退到 CPU
3. **中文支持**：目前仅支持中文语音识别和纪要生成
4. **音频格式**：支持 WAV、MP3、FLAC、M4A

## 🐛 常见问题

| 问题 | 解决方案 |
|------|---------|
| 模型下载慢 | 已使用 ModelScope 国内源，如仍慢可手动下载 |
| GPU 模式卡死 | 已默认使用 CPU 模式，无需额外配置 |
| Named Pipe 报错 | 关闭所有 Python 进程后重试 |
| 内存不足 | 关闭其他程序，或增加虚拟内存 |

## 📝 许可证

Apache-2.0

## 🙏 致谢

- [FunASR](https://github.com/modelscope/FunASR) - 阿里达摩院开源语音识别工具包
- [Qwen](https://github.com/QwenLM/Qwen) - 阿里通义千问大语言模型
- [OpenVINO](https://github.com/openvinotoolkit/openvino) - Intel 开源推理优化引擎
- [ModelScope](https://modelscope.cn) - 阿里魔搭社区模型平台

## 📧 联系方式

如有问题或建议，欢迎提 Issue 或 PR。
