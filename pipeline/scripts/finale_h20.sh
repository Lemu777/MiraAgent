#!/bin/bash
# finale_h20.sh — GGUF 恢复 → 12b 底座 textonly 修复 → e2bb 门禁 → 补训 e2ba/e2bb/12b → bench → 报告
set -o pipefail
G=/root/autodl-tmp/g2b
PY=/root/miniconda3/bin/python
LLC=""
for d in llama.cpp-musa llama.cpp; do
  [ -x $G/$d/build/bin/llama-quantize ] && [ -f $G/$d/convert_hf_to_gguf.py ] && { LLC=$G/$d; break; }
done
[ -z "$LLC" ] && { echo "NO-LLAMACPP-TREE"; exit 1; }
cd $G || exit 1
export HF_HUB_OFFLINE=1
mkdir -p logs out

echo "=== P1 GGUF-RECOVERY $(date) ==="
if [ ! -f out/9b-q5km.gguf ] && [ -f .part-00 ]; then
  for p in $(ls .part-* 2>/dev/null | sort); do cat "$p"; done > out/9b-q5km.gguf
  md5sum out/9b-q5km.gguf
fi
rebuildq () { # $1=name $2=hfdir $3="q4km q5km"
  $PY $LLC/convert_hf_to_gguf.py models/$2 --outtype f16 --outfile out/$1-f16.gguf || { echo "REB-$1-CONVERT-FAIL"; return 1; }
  for q in $3; do
    [ "$q" = q4km ] && T=Q4_K_M
    [ "$q" = q5km ] && T=Q5_K_M
    $LLC/build/bin/llama-quantize out/$1-f16.gguf out/$1-$q.gguf $T || { echo "REB-$1-$q-FAIL"; return 1; }
  done
  rm -f out/$1-f16.gguf
  echo "REB-$1-OK $(date)"
}
[ -f out/4b-q4km.gguf ] && [ -f out/4b-q5km.gguf ] || rebuildq 4b 4b-hf "q4km q5km"
[ -f out/9b-q4km.gguf ] || rebuildq 9b 9b-hf "q4km"
ls -lh out/*.gguf 2>/dev/null

echo "=== P2 FLAGSHIP-FIX $(date) ==="
if [ ! -f $G/FLAGSHIP-FIX-OK ]; then
  $PY scripts/fix_flagship12b.py > logs/fix_flagship.log 2>&1 && touch $G/FLAGSHIP-FIX-OK || { echo FLAGSHIP-FIX-FAIL; tail -5 logs/fix_flagship.log; exit 1; }
fi
tail -3 logs/fix_flagship.log

echo "=== P3 E2BB-GATE $(date) ==="
$PY scripts/verify_abl.py > logs/verify_abl.log 2>&1 && echo GATE-PASS || echo GATE-NONBLOCK-FAIL
tail -3 logs/verify_abl.log

echo "=== P4 TRAIN-ALL $(date) ==="
bash scripts/train_all_h20.sh || echo TRAIN-ALL-ERR

echo "=== P5 BENCH-ALL $(date) ==="
bash scripts/run_bench_all.sh || echo BENCH-ERR

echo "=== P6 REPORT $(date) ==="
md5sum out/*km.gguf > out/md5.txt
$PY scripts/gen_report.py || echo REPORT-ERR
echo "FINALE-ALL-DONE $(date)"
