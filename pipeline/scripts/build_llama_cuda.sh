#!/bin/bash
G=/root/autodl-tmp/g2b
LOG=$G/logs/build_llama_cuda.log
exec >> $LOG 2>&1
echo "=== LLC-CUDA BUILD START $(date) ==="
cd $G
[ -d llama.cpp ] || git clone --depth 1 https://github.com/ggml-org/llama.cpp.git llama.cpp 2>&1 | tail -2
cd llama.cpp
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=90 -DLLAMA_CURL=OFF 2>&1 | tail -3
cmake --build build -j14 --target llama-server llama-cli llama-quantize 2>&1 | tail -5
[ -x build/bin/llama-server ] && touch $G/LLC-CUDA-DONE && echo "LLC-CUDA-OK $(date)" || echo "LLC-CUDA-FAIL $(date)"
