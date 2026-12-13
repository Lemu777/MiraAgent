#!/bin/bash
# test_server.sh — 手动验证 llama-server 可用参数（S4000 softmax smem 修复: -b 512 -ub 256）
G=/root/autodl-tmp/g2b
LLC=$G/llama.cpp-musa
export LD_LIBRARY_PATH=/usr/local/musa/lib:/usr/local/musa/lib64:$LD_LIBRARY_PATH
LOG=$G/logs/teacher_test.log
TEACHER=$G/models/Qwen3.8-27B-Opus-Distill-v2-Q5_K_M.gguf
pkill -f "[l]lama-server"; sleep 3
setsid nohup $LLC/build/bin/llama-server -m "$TEACHER" -ngl 999 -np 8 -c 32768 -b 512 -ub 256 --port 8090 > $LOG 2>&1 < /dev/null &
echo "launched $(date +%T)"
for i in $(seq 1 40); do
  curl -s localhost:8090/health | grep -q ok && { echo "HEALTH-OK $(date +%T)"; break; }
  grep -q "MUSA error\|Aborted" $LOG && { echo "CRASH-AGAIN"; tail -5 $LOG; exit 1; }
  sleep 3
done
curl -s localhost:8090/v1/chat/completions -H "Content-Type: application/json" -d '{"messages":[{"role":"user","content":"用一句话介绍你自己"}],"max_tokens":40,"temperature":0}' | head -c 500
echo; echo "=== TEST-DONE $(date +%T) ==="
