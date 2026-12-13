#!/bin/bash
set -e
G=/root/autodl-tmp/g2b
cd $G
rm -rf llama.cpp
git clone --depth 1 https://gh-proxy.com/https://github.com/ggml-org/llama.cpp.git llama.cpp
cd llama.cpp
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=90 -DLLAMA_CURL=OFF
cmake --build build -j14 --target llama-server llama-cli llama-quantize
touch $G/LLC-CUDA-DONE
echo LLC-CUDA-OK
