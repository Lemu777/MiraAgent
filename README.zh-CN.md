# MiraAgent

<p align="center">
  <a href="README.md">English</a> | <a href="README.zh-CN.md">简体中文</a>
</p>

**MiraAgent** 是一组拟人度极高、Agent 能力特别优化的中文大模型家族，基于开源底座后训练，以轻量 GGUF 双量化发布，从笔记本到 GPU 服务器均可运行。

家族覆盖 5 个尺寸（有效 2.6B → 12.9B，E2B 线已迭代两代），每个提供 Q4_K_M / Q5_K_M 两种量化，附带可继续训练的 LoRA 权重、完整可复现训练产线与评测套件。

> 姊妹项目：[MiraChat](https://github.com/Lemu777) —— 同团队的对话向产品线。

## 亮点

- **极高的拟人度** —— 自然、有温度、口语化的中文对话风格，没有生硬的"助手腔"；角色扮演与长程闲聊是一等公民。
- **Agent 能力特别优化** —— 全家族针对工具调用精调：工具选择、参数格式化、无工具回复、多步工具链，每次发布都逐一评测。
- **小而快** —— 2.6B/4B/9B 版本在单张 H20 上经 llama.cpp 平均延迟约 0.8–1.2 s，消费级硬件也能跑。
- **开源闭环** —— 训练产线、评测器、每次发布的报告、LoRA 权重全部入库。**明确允许**将我们的模型输出用于你自己的训练与蒸馏。

## 模型一览

| 模型 | 底座家族 | 参数量 | Q4_K_M 得分* | Q5_K_M 得分* | 平均延迟* |
|---|---|---|---|---|---|
| **Mira-4B** | Qwen3 | 4.4B | 9/10 | 10/10 | 0.9 s |
| **Mira-9B** | Qwen3.5 | 8.8B | 9/10 | 9/10 | 1.1 s |
| **Mira-E2B-v1** | Gemma | 2.6B | 9/10 | 8/10 | 1.5 s |
| **Mira-E2B-v2** | Gemma | 2.6B | 9/10 | 9/10 | 1.5 s |
| **Mira-12B** | Gemma | 12.9B | 6/10 | 7/10 | 1.7 s |

\* 内部 10 题中文 Agent 评测（闲聊 / 角色扮演 / 知识 / 指令遵循 / 常识问答 / 长上下文 / 5 项工具调用任务），单卡 NVIDIA H20，llama.cpp。产线代号 `e2ba`/`e2bb` 对应 **Mira-E2B-v1**/**Mira-E2B-v2**。逐题原始记录见 [`evaluation/bench/`](evaluation/bench/)，完整 HTML 报告见 [`evaluation/REPORT.html`](evaluation/REPORT.html)。

## 快速开始

```bash
# 从 GitHub Releases 下载模型文件（见 weights/README.md）
./llama-server -m Mira-9B-q5_k_m.gguf --port 8756 --jinja -c 32768
```

```python
from openai import OpenAI
c = OpenAI(base_url="http://127.0.0.1:8756/v1", api_key="none")
r = c.chat.completions.create(model="mira", messages=[
    {"role": "user", "content": "今天工作特别累，陪我聊聊天吧"}])
print(r.choices[0].message.content)
```

## 让任意在线模型把 MiraAgent 当 subagent 用

[`skills/miraagent-subagent/SKILL.md`](skills/miraagent-subagent/SKILL.md) 是一个开箱即用的 Agent Skill，适用于任何支持 Agent Skills 格式的平台（Claude Code、Claude.ai 及兼容运行时）。一条命令（`bash scripts/setup.sh`）自动探测宿主机 GPU/CPU，选出**该机器跑得动的最大尺寸 MiraAgent**（显存不够时自动按层部分 GPU offload），自动安装 llama.cpp、下载并 MD5 校验权重、启动 OpenAI 兼容本地推理节点。宿主模型随即可把可下放的子任务（摘要、翻译、批量打标、小段代码、草稿）交给本地免费算力，省下 API token；skill 内置下放判定策略（哪些任务下放、哪些留在宿主）与单发/批量客户端脚本。

## 仓库结构

```
├── README.md / README.zh-CN.md     本文件
├── NOTICE.md                       许可与底座模型条款
├── LICENSE                         CC BY-NC-ND 4.0
├── skills/miraagent-subagent/      本地下放节点自动部署（skill + setup + client）
├── pipeline/
│   ├── scripts/                    训练 / 合成 / 合并 / 量化 / 评测脚本
│   └── configs/                    各模型 LoRA-SFT 配置（yaml）
├── evaluation/
│   ├── bench/                      10 份原始评测 JSON（5 模型 × 双量化）
│   └── REPORT.html                 完整交付报告（语料、训练、评测）
└── weights/README.md               模型文件下载与校验指引
```

## 产线概览

1. **语料** —— 多轨中文语料（闲聊、角色扮演、知识、指令、Agent 工具调用轨迹），去重 + 门禁。
2. **SFT** —— 各模型 LoRA/QLoRA 训练（LlamaFactory）；配置见 [`pipeline/configs/`](pipeline/configs/)，主驱动见 [`pipeline/scripts/train_all_h20.sh`](pipeline/scripts/train_all_h20.sh)。
3. **合并与量化** —— LoRA 合入底座，llama.cpp 转换并双量化（Q4_K_M + Q5_K_M）。
4. **评测** —— 每个构建跑 10 题 Agent 评测（[`pipeline/scripts/bench_h20.py`](pipeline/scripts/bench_h20.py)），生成报告（[`pipeline/scripts/gen_report.py`](pipeline/scripts/gen_report.py)）。

## 权重下载

全部模型文件以分卷形式挂在 GitHub Releases（GitHub 单文件 2 GB 上限）。下载、合并与 MD5 校验见 [`weights/README.md`](weights/README.md)。LoRA 权重（可直接续训）与 GGUF 一同发布。

## 许可与条款

- 代码、文档与权重均采用 **CC BY-NC-ND 4.0**（见 [LICENSE](LICENSE) 与 [NOTICE.md](NOTICE.md)）。
- **允许**：使用模型、运行推理、**以 MiraAgent 的输出做蒸馏 / 训练你自己的模型**（含商业产品）。
- **不允许**：再分发修改后的 MiraAgent 权重、将权重或物料用于商业用途、移除署名。
- 家族中基于 Gemma 系底座后训练的部分，使用时须同时遵守 [Gemma Terms of Use](https://ai.google.dev/gemma/terms)。

## 致谢

基于 LlamaFactory、llama.cpp 及 Qwen / Gemma 系开源底座构建，感谢相应作者。
