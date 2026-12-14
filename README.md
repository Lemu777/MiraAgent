# MiraAgent

<p align="center">
  <a href="README.md">English</a> | <a href="README.zh-CN.md">简体中文</a>
</p>

**MiraAgent** is a family of highly human-like, agent-optimized Chinese LLMs, post-trained from open-source base models and shipped as lightweight GGUF builds that run anywhere — from laptops to GPU servers.

The family covers 5 sizes (2.6B effective → 12.9B) across two generations of the E2B line, each released in two quantizations (Q4_K_M / Q5_K_M), with LoRA adapters for continued training, a full reproducible training pipeline, and an evaluation suite.

> Sibling project: [MiraChat](https://github.com/Lemu777) — chat-focused line by the same team.

## Highlights

- **Extreme human-likeness** — natural, warm, colloquial Chinese conversation style; none of the stiff "assistant tone". Role-play and long casual chats are first-class citizens.
- **Agent-first optimization** — every model in the family is tuned for tool-calling: correct tool selection, argument formatting, tool-free replies, and multi-step tool chains are all benchmarked per release.
- **Small and fast** — the 2.6B/4B/9B builds answer in ~0.8–1.2 s average latency on a single H20 GPU via llama.cpp, and run on consumer hardware.
- **Open loop** — training pipeline, evaluation harness, per-release reports, and LoRA adapters are all in the repo. Distillation of our models into your own training runs is explicitly allowed.

## Models

| Model | Base family | Params | Q4_K_M score* | Q5_K_M score* | Avg latency* |
|---|---|---|---|---|---|
| **Mira-4B** | Qwen3 | 4.4B | 9/10 | 10/10 | 0.9 s |
| **Mira-9B** | Qwen3.5 | 8.8B | 9/10 | 9/10 | 1.1 s |
| **Mira-E2B-v1** | Gemma | 2.6B | 9/10 | 8/10 | 1.5 s |
| **Mira-E2B-v2** | Gemma | 2.6B | 9/10 | 9/10 | 1.5 s |
| **Mira-12B** | Gemma | 12.9B | 6/10 | 7/10 | 1.7 s |

\* Internal 10-task Chinese agent benchmark (chat / role-play / knowledge / instruction / compliance / long-context / 5 tool-use tasks), single NVIDIA H20, llama.cpp. Legacy pipeline codes `e2ba`/`e2bb` in raw records map to **Mira-E2B-v1**/**Mira-E2B-v2**. Raw per-task records are in [`evaluation/bench/`](evaluation/bench/), full HTML report in [`evaluation/REPORT.html`](evaluation/REPORT.html).

## Quick start

```bash
# download a build from GitHub Releases (see weights/README.md)
./llama-server -m Mira-9B-q5_k_m.gguf --port 8756 --jinja -c 32768
```

```python
from openai import OpenAI
c = OpenAI(base_url="http://127.0.0.1:8756/v1", api_key="none")
r = c.chat.completions.create(model="mira", messages=[
    {"role": "user", "content": "今天工作特别累，陪我聊聊天吧"}])
print(r.choices[0].message.content)
```

## Use as a subagent from any online model

[`skills/miraagent-subagent/SKILL.md`](skills/miraagent-subagent/SKILL.md) is a ready-to-use Agent Skill for any Agent-Skills-compatible platform (Claude Code, Claude.ai, and compatible runtimes). One command — `bash scripts/setup.sh` — auto-detects the host GPU/CPU, selects the **largest MiraAgent build the machine can run** (falling back to partial GPU layer offload when VRAM is tight), installs llama.cpp, downloads and MD5-verifies the weights, and launches an OpenAI-compatible local node. The host model then offloads delegatable sub-tasks (summaries, translation, bulk tagging, small code, drafts) to this free local compute and saves API tokens; the skill ships a delegation policy for what to offload vs. keep, plus a one-shot/batch client.

## Repository layout

```
├── README.md / README.zh-CN.md     this file
├── NOTICE.md                       license & base-model terms
├── LICENSE                         CC BY-NC-ND 4.0
├── skills/miraagent-subagent/      auto-deploy local offload node (skill + setup + client)
├── pipeline/
│   ├── scripts/                    training / synthesis / merge / quant / bench
│   └── configs/                    per-model LoRA-SFT configs (yaml)
├── evaluation/
│   ├── bench/                      10 raw JSON benchmark records (all 5 models × 2 quants)
│   └── REPORT.html                 full delivery report (corpus, training, eval)
└── weights/README.md               how to download & verify model files
```

## Pipeline overview

1. **Corpus** — multi-track Chinese corpus (casual chat, role-play, knowledge, instruction, agent tool-use traces), deduplicated + gated.
2. **SFT** — LoRA/QLoRA per model via LlamaFactory; configs in [`pipeline/configs/`](pipeline/configs/), driver in [`pipeline/scripts/train_all_h20.sh`](pipeline/scripts/train_all_h20.sh).
3. **Merge & quantize** — LoRA merged into base, converted and dual-quantized (Q4_K_M + Q5_K_M) with llama.cpp.
4. **Evaluation** — 10-task agent benchmark per build ([`pipeline/scripts/bench_h20.py`](pipeline/scripts/bench_h20.py)), report generation ([`pipeline/scripts/gen_report.py`](pipeline/scripts/gen_report.py)).

## Weights

All model files are attached to GitHub Releases as split volumes (GitHub's 2 GB per-file limit). See [`weights/README.md`](weights/README.md) for download, re-join, and MD5 verification instructions. LoRA adapters (continued-training-ready) are published alongside the GGUF builds.

## License & terms

- Code, docs and weights are licensed under **CC BY-NC-ND 4.0** (see [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md)).
- **You MAY**: use the models, run inference, and **distill / train on MiraAgent outputs** for your own models (including commercial products).
- You may NOT: redistribute modified MiraAgent weights, use the weights or artifacts commercially, or remove attribution.
- Because parts of the family are post-trained from Gemma-based bases, use of those builds must also comply with the [Gemma Terms of Use](https://ai.google.dev/gemma/terms).

## Acknowledgements

Built on LlamaFactory, llama.cpp, and open base models from the Qwen / Gemma families. Thanks to their authors.
