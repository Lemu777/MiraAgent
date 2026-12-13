#!/bin/bash
# sync_flagship.sh — 旗舰归一器: A/B 任一完成 → 归位 flagship-12b-v2 → touch FLAGSHIP12B-DONE
G=/root/autodl-tmp/g2b
while true; do
  [ -f $G/FLAGSHIP12B-DONE ] && exit 0
  # C 仓(huihui-V1) 最高优先: 缓存热完成快
  if [ -f $G/FLAGSHIP12B-C-DONE ]; then
    pkill -f "yuxinlu1/gemma-4-12B" 2>/dev/null; pkill -f "Huihui-gemma-4-12B" 2>/dev/null; sleep 5
    rm -rf $G/models/flagship-12b-v2 $G/models/flagship-12b-v2-b
    mv $G/models/flagship-12b-v1-huihui $G/models/flagship-12b-v2
    touch $G/FLAGSHIP12B-DONE
    echo "SYNC-FROM-C $(date)" > $G/logs/sync_flagship.log
    exit 0
  fi
  if [ -f $G/FLAGSHIP12B-B-DONE ]; then
    pkill -f "yuxinlu1/gemma-4-12B" 2>/dev/null; sleep 5
    rm -rf $G/models/flagship-12b-v2
    mv $G/models/flagship-12b-v2-b $G/models/flagship-12b-v2
    touch $G/FLAGSHIP12B-DONE
    echo "SYNC-FROM-B $(date)" > $G/logs/sync_flagship.log
    exit 0
  fi
  # A 仓完整性检查: safetensors 总量 >= 20G 即视为完成(防 mega_restore 校验卡壳)
  T=$(du -sm $G/models/flagship-12b-v2 2>/dev/null | cut -f1)
  if [ -n "$T" ] && [ "$T" -ge 20000 ]; then
    $PY=/usr/bin/python3
    /usr/bin/python3 - "$G/models/flagship-12b-v2" <<'PYEOF' && touch $G/FLAGSHIP12B-DONE && echo "SYNC-FROM-A $(date)" > $G/logs/sync_flagship.log && exit 0
import json, os, struct, sys
d = sys.argv[1]; bad = []; total = 0
for root, _, files in os.walk(d):
    for f in files:
        p = os.path.join(root, f)
        if f.endswith('.safetensors'):
            with open(p, 'rb') as h: hl = struct.unpack('<Q', h.read(8))[0]
            if not (10 < hl < 100_000_000): bad.append(p); continue
            try:
                j = json.loads(open(p, 'rb').read(8 + hl)[8:])
                if not j: bad.append(p)
            except Exception: bad.append(p)
        total += os.path.getsize(p)
print(f'A-verify: total={total//1048576}MB bad={len(bad)}')
sys.exit(1 if bad or total < 20_000_000_000 else 0)
PYEOF
  fi
  sleep 60
done
