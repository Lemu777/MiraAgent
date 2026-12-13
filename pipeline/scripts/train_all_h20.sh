#!/bin/bash
# train_all_h20.sh — H20 五模型产线: e2ba→e2bb→4b→9b→12b旗舰 (SFT→merge→GGUF Q4+Q5→md5)
# CUDA 版: llama.cpp 树自适应探测(musa fork 兼容 CUDA / 或官方 llama.cpp)
set -o pipefail
G=/root/autodl-tmp/g2b
PY=${T_PATH:-/root/miniconda3/bin/python}
export HF_HUB_OFFLINE=1
cd $G
mkdir -p $G/out

LLC=""
for d in llama.cpp-musa llama.cpp; do
  [ -x $G/$d/build/bin/llama-quantize ] && [ -f $G/$d/convert_hf_to_gguf.py ] && { LLC=$G/$d; break; }
done
[ -z "$LLC" ] && { echo "NO-LLAMACPP-TREE"; exit 1; }
echo "USING LLC=$LLC"

run_one () { # $1=name $2=cfg $3=base_model_dir
  local NAME=$1 CFG=$2 BASE=$3
  [ -f $G/out/$NAME-q4km.gguf ] && [ -f $G/out/$NAME-q5km.gguf ] && { echo "[$NAME] already done, skip"; return 0; }
  [ -f $CFG ] || { echo "[$NAME] NO-CFG $CFG"; return 1; }
  [ -d "$BASE" ] || { echo "[$NAME] NO-BASE $BASE (skip, 可后补)"; return 1; }
  echo "===== [$NAME] TRAIN start $(date) ====="
  if ! $PY -c "import llamafactory,torch" 2>/dev/null || [ -f $G/FORCE_PLAIN_TRAIN ]; then
    echo "[$NAME] using PLAIN trainer"
    $PY $G/scripts/train_lora_plain.py $CFG 2>&1 | tee $G/logs/train_$NAME.log | tail -5 \
      || { echo "[$NAME] PLAIN-TRAIN-FAIL"; return 1; }
  else
    $PY -m llamafactory.cli train $CFG 2>&1 | tee $G/logs/train_$NAME.log | tail -3 \
      || { echo "[$NAME] LF-FAIL -> PLAIN retry"; \
           $PY $G/scripts/train_lora_plain.py $CFG 2>&1 | tee -a $G/logs/train_$NAME.log | tail -5 \
             || { echo "[$NAME] TRAIN-FAIL"; return 1; }; }
  fi
  local HFDIR=$G/models/$NAME-hf
  local AD=$(grep '^output_dir' $CFG | cut -d':' -f2 | tr -d ' ')
  [ -f $AD/trainer_log.jsonl ] && cp $AD/trainer_log.jsonl $G/logs/loss_$NAME.jsonl
  echo "[$NAME] merge from $AD"
  $PY $G/scripts/merge_lora.py --base $BASE --adapter $AD --out $HFDIR || { echo "[$NAME] MERGE-FAIL"; return 1; }
  $PY $LLC/convert_hf_to_gguf.py $HFDIR --outtype f16 --outfile $G/out/$NAME-f16.gguf || { echo "[$NAME] CONVERT-FAIL"; return 1; }
  $LLC/build/bin/llama-quantize $G/out/$NAME-f16.gguf $G/out/$NAME-q4km.gguf Q4_K_M || { echo "[$NAME] QUANT4-FAIL"; return 1; }
  $LLC/build/bin/llama-quantize $G/out/$NAME-f16.gguf $G/out/$NAME-q5km.gguf Q5_K_M || { echo "[$NAME] QUANT5-FAIL"; return 1; }
  rm -f $G/out/$NAME-f16.gguf
  md5sum $G/out/$NAME-q4km.gguf $G/out/$NAME-q5km.gguf >> $G/out/md5.txt
  echo "===== [$NAME] DONE $(date) ====="
}

[ -f $G/data/sft_12m.jsonl ] || { echo "MISSING sft_12m.jsonl"; exit 1; }
[ -f $G/data/sft_30m.jsonl ] || { echo "MISSING sft_30m.jsonl"; exit 1; }
$PY -c "import json;d=json.load(open('$G/data/dataset_info.json'));assert 'g2b_sft_30m' in d and 'g2b_sft_12m' in d;print('DINFO-CHECK-OK')" || { echo "DINFO-BAD"; exit 1; }

run_one e2ba $G/configs/train_sft.yaml $G/models/e2b-reverse
run_one e2bb $G/configs/train_sft_e2bb.yaml $G/models/<your-gemma-e2b-base-dir>
run_one 4b $G/configs/train_sft_4b.yaml $G/models/<your-agentcpm-base-dir>
run_one 9b $G/configs/train_sft_9b.yaml $G/models/mimo-9b-heretic
run_one 12b $G/configs/train_sft_flagship12b.yaml $G/models/flagship-12b-v2

touch $G/READY_FOR_TRAIN
echo "TRAIN_ALL_DONE $(date)"
