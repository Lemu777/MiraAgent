#!/bin/bash
# SYNTH2.sh — 修复版: 教师 -c 65536(每槽8192, 修 W1 HTTPError 1536-slot 限制) + 冒烟 + 8轨 + Mira + 接 chain SKIP_SYNTH=1
G=/root/autodl-tmp/g2b
LLC=""
for d in llama.cpp-musa llama.cpp; do
  [ -x $G/$d/build/bin/llama-server ] && { LLC=$G/$d; break; }
done
[ -z "$LLC" ] && { echo "NO-LLAMACPP"; exit 1; }
PY=/root/miniconda3/bin/python
export HF_ENDPOINT=https://hf-mirror.com
cd $G
mkdir -p logs seeds out
echo "=== SYNTH2 START $(date) ==="
nvidia-smi -L || { echo "NO-CUDA-DEV"; exit 1; }
TEACHER=$G/models/Qwen3.8-27B-Opus-Distill-v2-Q5_K_M.gguf
[ -f "$TEACHER" ] || { echo "NO-TEACHER"; exit 1; }
pkill -f "[l]lama-server" 2>/dev/null; sleep 3
setsid nohup $LLC/build/bin/llama-server -m "$TEACHER" -ngl 999 -np 8 -c 65536 --jinja --port 8090 > logs/teacher_server.log 2>&1 < /dev/null &
for i in $(seq 1 60); do curl -s localhost:8090/health | grep -q ok && break; sleep 10; done
curl -s localhost:8090/health | grep -q ok || { echo "SERVER-FAIL"; tail -8 logs/teacher_server.log; exit 1; }
SMOKE=$(curl -s localhost:8090/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"teacher","messages":[{"role":"user","content":"请用一句话介绍你自己。"}],"max_tokens":40,"temperature":0.2}' | $PY -c "
import json,sys
try: print(json.load(sys.stdin)['choices'][0]['message']['content'])
except Exception as e: print('PARSE-ERR',e)")
echo "SMOKE: $SMOKE"
echo "$SMOKE" | $PY -c "
import sys,re
t=sys.stdin.read()
print('SMOKE-OK' if re.search(r'[\u4e00-\u9fa5]',t) else 'SMOKE-GIBBERISH')
" | grep -q SMOKE-OK || { echo "SMOKE-GIBBERISH — ABORT"; tail -20 logs/teacher_server.log; exit 1; }
echo "SERVER-OK $(date)"

# 反解: 防重 kick (已活则不重复点火)
if pgrep -f "e2ba_reverse_h2[0]" >/dev/null; then
  echo "E2BA-REVERSE already running (不重复点火)"
elif [ ! -f $G/models/e2b-reverse/model.safetensors.index.json ] \
   && [ -f $G/models/e2b-original-mirror/model-00003-of-00003.safetensors ] \
   && [ -f $G/models/gemma4-e2b-claude-coder.Q4_K_M.gguf ]; then
  ( setsid nohup $PY $G/scripts/e2ba_reverse_h20.py > logs/e2ba_reverse.log 2>&1 < /dev/null & )
  echo "E2BA-REVERSE kicked (背景, 与合成并行)"
fi

MIRA_ROOT=/root/autodl-tmp/mira
S() {
  echo "--- SYNTH $1 quota=$2 $(date)"
  EXTRA=""
  [ -n "$4" ] && EXTRA="--seeds $G/seeds/$4"
  $PY $G/scripts/teacher_synth_v2.py --track $1 --quota $2 --maxtok $3 $EXTRA || echo "SYNTH-$1-ERR"
}
S W1 16 1200 novel_selected.jsonl
S W2 120 2400 seeds_W2.jsonl
S K 150 2000
S M 60 2000
S T 60 2400 seeds_T.jsonl
S A 250 1600
S G 120 1600

if [ -d $MIRA_ROOT/handoff_mira3/code ]; then
  echo "--- MIRA start $(date)"
  timeout 1800 env MIRA_URL=http://127.0.0.1:8090/v1/chat/completions \
    $PY $G/scripts/mira_writer.py > logs/mira_gen.log 2>&1 || echo "MIRA-TIMEOUT/ERR (不阻塞)"
  echo "--- MIRA done $(date) files=$(ls $MIRA_ROOT/themes_raw 2>/dev/null | wc -l)"
fi

echo "=== SYNTH2 DONE $(date) → 接 chain SKIP_SYNTH=1 (abl→verify→build→train→quant→bench→report→pack) ==="
SKIP_SYNTH=1 bash $G/scripts/chain_h20_v1.sh
