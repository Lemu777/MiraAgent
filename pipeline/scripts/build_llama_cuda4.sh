#!/bin/bash
# 无卡 2GB cgroup 下的串行 CUDA 构建 (-j1)
G=/root/autodl-tmp/g2b
export PATH=/usr/local/cuda/bin:/root/miniconda3/bin:$PATH
cd $G/llama.cpp || exit 1
echo "START $(date) mem_max=$(cat /sys/fs/cgroup/memory.max)"
for T in llama-quantize llama-cli llama-server; do
  echo "=== TARGET $T $(date)"
  cmake --build build -j1 --target $T || { echo "FAIL-$T $(date)"; exit 1; }
done
touch $G/LLC-CUDA-DONE
echo "LLC-CUDA-OK $(date)"
