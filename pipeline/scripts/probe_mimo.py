#!/usr/bin/env python3
"""probe_mimo.py — 服务器侧探针: 精确搜 MiMo 系列 + heretic GGUF/官方 repo 存活性, 结果落盘"""
import json, subprocess, urllib.request

M = 'https://hf-mirror.com'
HF = 'https://huggingface.co'
out = open('/root/autodl-tmp/g2b/logs/probe_mimo.txt', 'w')

def api(url):
    try:
        with urllib.request.urlopen(url, timeout=40) as r:
            return json.load(r)
    except Exception as e:
        return {'ERR': f'{type(e).__name__}: {e}'}

def head(url):
    try:
        req = urllib.request.Request(url, method='HEAD')
        with urllib.request.urlopen(req, timeout=40) as r:
            ce = r.headers.get('X-Error-Code', 'none')
            return f'{r.status} err={ce} len={r.headers.get("Content-Length")}'
    except urllib.error.HTTPError as e:
        return f'HTTP{e.code} err={e.headers.get("X-Error-Code","-")}'
    except Exception as e:
        return f'{type(e).__name__}'

# 1) 精确搜索
for q in ('MiMo-V2.6-Distill', 'MiMo-V2', 'heretic MiMo'):
    ms = api(f'{M}/api/models?search={urllib.request.quote(q)}&limit=30')
    if isinstance(ms, dict) and 'ERR' in ms:
        out.write(f'search[{q}] ERR {ms["ERR"]}\n'); continue
    out.write(f'search[{q}] {len(ms)} hits:\n')
    for m in ms[:15]:
        out.write(f'  {m["id"]}\n')

# 2) XiaomiMiMo 官方所有 repo
ms = api(f'{M}/api/models?author=XiaomiMiMo&limit=50')
if isinstance(ms, list):
    out.write(f'XiaomiMiMo author repos: {len(ms)}\n')
    for m in ms:
        out.write(f'  {m["id"]}\n')
else:
    out.write(f'XiaomiMiMo ERR {ms.get("ERR")}\n')

# 3) heretic 各文件存活
base = 'saidutta69/MiMo-V2.6-Distill-Qwen-9B-heretic/resolve/main'
for f in ('model-0001-of-00004.safetensors',
          'MiMo-V2.6-Distill-Qwen-9B-heretic-Q8_0.gguf',
          'MiMo-V2.6-Distill-Qwen-9B-heretic-Q4_K_M.gguf',
          'MiMo-V2.6-Distill-Qwen-9B-heretic-F16.gguf'):
    out.write(f'HF {f}: {head(f"{HF}/{base}/{f}")}\n')

out.write('PROBE-DONE\n')
out.close()
