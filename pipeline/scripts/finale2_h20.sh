#!/bin/bash
# finale2_h20.sh — 数据盘恢复后的检测式全续跑：GGUF重建 → flagship探测式修复 → 补训 → bench → 报告
set -o pipefail
G=/root/autodl-tmp/g2b
PY=/root/miniconda3/bin/python
LLC=""
[ -x $G/llama.cpp/build/bin/llama-quantize ] && [ -f $G/llama.cpp/convert_hf_to_gguf.py ] && LLC=$G/llama.cpp
[ -z "$LLC" ] && { echo "NO-LLAMACPP"; exit 1; }
cd $G || exit 1
mkdir -p logs out
export HF_HUB_OFFLINE=1

echo "=== P1 GGUF-REBUILD $(date) ==="
rebuildq () { # name hfdir quants
  [ -f out/$1-q4km.gguf ] && [ -f out/$1-q5km.gguf ] && { echo "SKIP-$1"; return 0; }
  $PY $LLC/convert_hf_to_gguf.py models/$2 --outtype f16 --outfile out/$1-f16.gguf || { echo "REB-$1-CONVERT-FAIL"; return 1; }
  for q in $3; do
    [ "$q" = q4km ] && T=Q4_K_M
    [ "$q" = q5km ] && T=Q5_K_M
    [ -f out/$1-$q.gguf ] || $LLC/build/bin/llama-quantize out/$1-f16.gguf out/$1-$q.gguf $T || { echo "REB-$1-$q-FAIL"; return 1; }
  done
  rm -f out/$1-f16.gguf
  echo "REB-$1-OK $(date)"
}
du -s models/4b-hf 2>/dev/null | awk '{exit !($1>1000)}' && rebuildq 4b 4b-hf "q4km q5km"
du -s models/9b-hf 2>/dev/null | awk '{exit !($1>1000)}' && rebuildq 9b 9b-hf "q4km q5km"
ls -lh out/*.gguf 2>/dev/null

echo "=== P2 FLAGSHIP-FIX $(date) ==="
if grep -q '"model_type": "gemma4_text"' models/flagship-12b-v2/config.json 2>/dev/null; then
  echo FLAGSHIP-ALREADY-FIXED
else
  $PY scripts/fix_flagship12b.py > logs/fix_flagship.log 2>&1 || { echo FLAGSHIP-FIX-FAIL; tail -5 logs/fix_flagship.log; exit 1; }
  tail -2 logs/fix_flagship.log
fi

echo "=== P4 TRAIN-ALL $(date) ==="
bash scripts/train_all_h20.sh || echo TRAIN-ALL-ERR

echo "=== P5 BENCH-ALL $(date) ==="
bash scripts/run_bench_all.sh || echo BENCH-ERR

echo "=== P6 REPORT $(date) ==="
md5sum out/*km.gguf > out/md5.txt
$PY - <<'PYEOF'
import json, os
m = {}
for line in open('out/md5.txt'):
    parts = line.split()
    if len(parts) == 2:
        m[os.path.basename(parts[1])] = parts[0]
json.dump(m, open('out/MANIFEST.json', 'w'), indent=1)
print('MANIFEST', len(m))
PYEOF
$PY scripts/gen_report.py || echo REPORT-ERR
echo "FINALE2-ALL-DONE $(date)"
