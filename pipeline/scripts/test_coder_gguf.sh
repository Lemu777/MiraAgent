#!/bin/bash
# test_coder_gguf.sh — coder GGUF 判别测试: 区分二进制问题 vs 27B量化kernel问题
G=/root/autodl-tmp/g2b
LLC=$G/llama.cpp-musa
export LD_LIBRARY_PATH=/usr/local/musa/lib:/usr/local/musa/lib64:$LD_LIBRARY_PATH
CODER=$G/models/gemma4-e2b-claude-coder.Q4_K_M.gguf
[ -s "$CODER" ] || { echo "NO-CODER-GGUF"; exit 1; }
timeout 300 $LLC/build/bin/llama-cli -m "$CODER" -ngl 99 -p "The capital of France is" -n 24 --temp 0 2>&1 | tail -8
