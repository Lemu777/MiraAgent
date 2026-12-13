---
name: miraagent-subagent
description: Deploy MiraAgent (a highly human-like, agent-optimized Chinese LLM family) as a local sub-agent behind any host model. Use when the host agent needs a warm human-like Chinese chat partner, role-play partner, or a Chinese assistant for delegated sub-tasks; this skill installs llama.cpp, downloads a MiraAgent GGUF build, starts an OpenAI-compatible local server, and exposes call conventions.
---

# MiraAgent Subagent

One skill, zero manual setup: after installing this skill, the host model (Claude,
GPT, or any Agent-Skills-compatible runtime) can spin up a local MiraAgent server
and delegate sub-tasks to it.

## When to delegate to MiraAgent

- Warm, human-like **Chinese** casual conversation or emotional companionship
- Chinese **role-play** scenarios
- Chinese general Q&A / writing help where an "assistant tone" is unwanted
- Any delegated sub-task you want handled by a smaller, fast local model

For English-only tasks or heavy tool-use orchestration, prefer the host model itself.

## Step 1 — Environment check

```bash
# llama.cpp present?
command -v llama-server || ls ~/.local/bin/llama-server 2>/dev/null || echo NEED_INSTALL
# a MiraAgent GGUF already downloaded?
ls ~/models/Mira*-q*_k_m*.gguf 2>/dev/null || ls /workspace/.models/*.gguf 2>/dev/null || echo NEED_DOWNLOAD
```

## Step 2 — Install llama.cpp (if needed)

```bash
# Linux (prebuilt CUDA build)
mkdir -p ~/.local/bin
curl -L https://github.com/ggml-org/llama.cpp/releases/latest/download/llama-b0000-bin-ubuntu-x64.zip -o /tmp/llama.zip \
  && unzip -o /tmp/llama.zip -d ~/.local/llamacpp && find ~/.local/llamacpp -name llama-server -exec cp {} ~/.local/bin/ \;
# macOS
brew install llama.cpp
```

If the exact release asset name differs, list assets from
`https://api.github.com/repos/ggml-org/llama.cpp/releases/latest` and pick the
build matching the OS, then proceed.

## Step 3 — Download a MiraAgent build

Download from the Releases page of https://github.com/Lemu777/MiraAgent
(see `weights/README.md` in that repo for exact asset names and MD5s).
Recommended: `Mira-9B` Q4_K_M for laptops, `Mira-4B` Q4_K_M for low RAM,
`Mira-12B` for max quality on GPU boxes. Files are split volumes — re-join:

```bash
cat Mira-9B-q4_k_m.gguf.part-* > Mira-9B-q4_k_m.gguf
md5sum -c <(grep 'Mira-9B-q4_k_m.gguf' PARTS_MD5.txt)
```

Store under `~/models/`.

## Step 4 — Start the local server

```bash
nohup ~/.local/bin/llama-server \
  -m ~/models/Mira-9B-q4_k_m.gguf \
  --port 8756 --host 127.0.0.1 --jinja -c 32768 \
  --api-key mira-local > ~/.cache/mira-server.log 2>&1 &
# wait until: curl -s http://127.0.0.1:8756/health
```

## Step 5 — Call MiraAgent as a subagent

OpenAI-compatible endpoint. From the host agent, issue:

```bash
curl -s http://127.0.0.1:8756/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer mira-local" \
  -d '{
    "model": "mira",
    "messages": [
      {"role": "system", "content": "你是 Mira，一位真实自然的朋友。说话口语化、有温度，绝不使用助手腔。"},
      {"role": "user", "content": "<delegated user turn>"}
    ],
    "temperature": 0.85
  }'
```

Python:

```python
from openai import OpenAI
mira = OpenAI(base_url="http://127.0.0.1:8756/v1", api_key="mira-local")
reply = mira.chat.completions.create(
    model="mira",
    messages=[{"role": "user", "content": delegated_task}],
    temperature=0.85,
).choices[0].message.content
```

## Delegation conventions

- Pass the sub-task as a single `user` message; keep the system prompt above
  (or adapt the persona, never remove it) for best human-likeness.
- MiraAgent is chat-oriented: for tool calls the host model should orchestrate
  tools itself and only delegate the natural-language parts to MiraAgent.
- Stop the server when done: `pkill -f "llama-server.*8756"`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `connection refused` | server not up yet — poll `/health` up to 60 s |
| gibberish output | wrong build/architecture — re-download and verify MD5 |
| OOM on load | use `Mira-4B-q4_k_m.gguf` or add `-ngl 0` (CPU mode) |
| port busy | change `--port` and the base_url accordingly |
