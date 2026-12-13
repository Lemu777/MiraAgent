#!/bin/bash
set -e
G=/root/autodl-tmp/g2b
export PATH=/usr/local/cuda/bin:/root/miniconda3/bin:$PATH
pip install -q cmake >/dev/null 2>&1 || true
cmake --version | head -1
nvcc --version | tail -1
cd $G/llama.cpp
rm -rf build
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=90 -DLLAMA_CURL=OFF
cmake --build build -j14 --target llama-server llama-cli llama-quantize
touch $G/LLC-CUDA-DONE
echo LLC-CUDA-OK
