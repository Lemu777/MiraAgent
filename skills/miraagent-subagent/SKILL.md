---
name: miraagent-subagent
description: Offload delegatable LLM sub-tasks to a free local MiraAgent model to save paid API tokens. Auto-detects host hardware (NVIDIA CUDA / AMD ROCm / Apple Metal / Intel Vulkan / CPU), selects the LARGEST MiraAgent build the machine can run (with partial GPU layer offload when VRAM is tight), installs llama.cpp, downloads and MD5-verifies the GGUF, launches an OpenAI-compatible local server, and provides a token-saving delegation policy plus one-shot/batch client scripts.
---

# MiraAgent Local Sub-agent (token-saving offload node)

MiraAgent turns spare local compute into a free inference node. The host model
stays the brain; mechanical, well-specified sub-tasks are offloaded to the
local node so they cost zero API tokens. This skill makes deployment fully
automatic: hardware detection → largest-fit model selection → dependency
install → verified download → server launch.

## When to offload to MiraAgent (delegation policy)

**Default mindset: offload first, keep exceptions local.** Every sub-task you
hand to the local node is tokens you never spend on the paid API.

Offload when the task is:

| Task shape | Examples |
|---|---|
| Mechanical text transform | summarize, rewrite, translate, tone-shift, format convert, extract fields |
| Bulk small tasks (≥3 items) | classify/tag/score a list, generate N variants, clean N records |
| Well-specified generation | drafts (email, notice, caption), naming, headlines, template filling |
| Simple, self-contained code | small Python/JS functions, regex, one-off scripts, code explanation |
| Common-knowledge Q&A | stable facts, definitions, how-tos that don't need freshness |

Keep on the host when the task needs: multi-step reasoning/planning, tool/API
orchestration decisions, very recent knowledge, context longer than the node's
window, or high-stakes judgment (irreversible actions, security).

Quality gate: spot-check offloaded results. If a class of task repeatedly
fails quality checks, stop offloading that class — that's the node's ceiling.

## Setup (fully automatic)

```bash
bash scripts/setup.sh           # does everything below
bash scripts/setup.sh --dry-run # preview: detected hardware + chosen build, no changes
```

The script, in order:

1. **Detects hardware** — NVIDIA (CUDA), AMD (Vulkan), Apple (Metal,
   unified-memory aware), Intel dGPU (Vulkan), or plain CPU.
2. **Picks the largest build the machine can run** — prefers a bigger model
   over a smaller one; if the whole model doesn't fit in VRAM it computes
   **partial GPU offload** (`-ngl` layers) instead of downgrading, e.g. a
   10 GB card runs Mira-12B with half the layers on GPU. Q5_K_M is chosen
   when VRAM allows; otherwise Q4_K_M. CPU-only hosts get the largest build
   that stays responsive.
3. **Installs llama.cpp** — Homebrew on macOS; prebuilt CUDA/Vulkan/CPU zip
   on Linux/WSL2, backend matched to detected GPU.
4. **Downloads + MD5-verifies** the GGUF from the
   [Releases](https://github.com/Lemu777/MiraAgent/releases) (split volumes
   auto-joined; resumable downloads).
5. **Launches** an OpenAI-compatible server on `127.0.0.1:8756` and polls
   `/health`.

Overrides: `--model Mira-4B --quant q5_k_m`, `--ngl 20`, `--port 8901`.

Expected selection (auto):

| Host | Build | Rough speed |
|---|---|---|
| 12 GB+ VRAM | Mira-12B (q5 if it fits), full GPU | 25–60 tok/s |
| 6–11 GB VRAM | Mira-12B q4, partial offload | 5–25 tok/s |
| 5 GB VRAM | Mira-9B q4, partial offload | 6–10 tok/s |
| 4 GB VRAM | Mira-4B q4, partial offload | 8–15 tok/s |
| ≤3 GB VRAM / no GPU | largest of E2B-v2 / 4B / 9B per RAM | 3–12 tok/s |

## Call conventions

Plain curl / any OpenAI SDK (`base_url=http://127.0.0.1:8756/v1`,
`api_key=mira-local`):

```bash
curl -s http://127.0.0.1:8756/v1/chat/completions \
  -H "Content-Type: application/json" -H "Authorization: Bearer mira-local" \
  -d '{"model":"mira","temperature":0.4,"messages":[
       {"role":"system","content":"直接给出任务要求的结果，不加寒暄。"},
       {"role":"user","content":"<offloaded sub-task>"}]}'
```

Client script (zero dependencies):

```bash
python3 scripts/mira.py "总结这段话：……"          # one-shot
python3 scripts/mira.py -t 0.7 "翻译成英文：……"
cat tasks.jsonl | python3 scripts/mira.py --batch --parallel 8   # bulk offload
```

Tips for delegation: keep each offloaded prompt self-contained (paste any
needed context into it), set low temperature (0.2–0.5) for mechanical tasks,
and use `--batch` for lists — throughput is free, so chunk aggressively.

## Platform support

| Platform | Backend | How setup.sh installs |
|---|---|---|
| Linux + NVIDIA | CUDA | prebuilt zip (Vulkan fallback) |
| Linux + AMD | Vulkan | prebuilt zip |
| Linux + Intel dGPU | Vulkan | prebuilt zip |
| Linux / WSL2, CPU-only | CPU | prebuilt zip |
| Apple Silicon | Metal | Homebrew (unified-memory sized) |
| Apple Intel | Metal/CPU | Homebrew |
| Windows native | — | run inside WSL2, or install llama.cpp + GGUF manually |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `connection refused` | server still loading — poll `/health` up to 120 s |
| slow first token | model swapping to CPU layers — reduce context (`-c`) or accept it |
| OOM on load | re-run with `--ngl` lower, or `--model Mira-4B` |
| gibberish output | corrupted join — delete GGUF, re-run (re-download + MD5) |
| port busy | script auto-increments the port; check the summary banner |
| CUDA build won't start | driver/runtime mismatch — install a Vulkan build instead |
