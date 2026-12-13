#!/bin/bash
# run_bench_all.sh — 五模型 × 双量化 全量 benchmark (chat+agent)
G=/root/autodl-tmp/g2b
PY=/root/miniconda3/bin/python
cd $G
for TAG in q4km q5km; do
  for M in e2ba e2bb 4b 9b 12b; do
    GG=$G/out/$M-$TAG.gguf
    [ -f "$GG" ] || { echo "[$M-$TAG] NO-GGUF skip"; continue; }
    echo "===== BENCH $M $TAG $(date)"
    $PY $G/scripts/bench_h20.py --gguf "$GG" --name $M --tag $TAG 2>&1 | tail -14
  done
done
echo "BENCH-ALL-DONE $(date)"
