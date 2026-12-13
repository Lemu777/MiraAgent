#!/bin/bash
# rebuild_llama_full.sh — llama.cpp-musa 全量干净重编
G=/root/autodl-tmp/g2b
LLC=$G/llama.cpp-musa
export PATH=/usr/local/musa/bin:$PATH
export LD_LIBRARY_PATH=/usr/local/musa/lib:/usr/local/musa/lib64:$LD_LIBRARY_PATH
LOG=$G/logs/rebuild_full.log
echo "=== REBUILD-FULL START $(date) ===" >> $LOG
cd $LLC
rm -rf build
cmake -B build -DCMAKE_BUILD_TYPE=Release -DGGML_MUSA=ON -DLLAMA_CURL=OFF -DBUILD_SHARED_LIBS=ON >> $LOG 2>&1 || { echo "CMAKE-FAIL" >> $LOG; exit 1; }
cmake --build build -j 12 >> $LOG 2>&1 || { echo "BUILD-FAIL" >> $LOG; exit 1; }
touch $G/LLM-REBUILD-DONE
echo "REBUILD-OK $(date)" >> $LOG
# 编完自动重判
bash $G/scripts/judge_rerun.sh >> $LOG 2>&1
echo "=== REBUILD-FULL END $(date) ===" >> $LOG
