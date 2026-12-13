#!/usr/bin/env python3
"""map_compare.py — 对照官方E2B safetensors名 vs coder GGUF名+形状，生成映射表"""
import json, struct, sys, collections

def st_keys(path):
    out = {}
    with open(path, "rb") as f:
        hl = struct.unpack("<Q", f.read(8))[0]
        hdr = json.loads(f.read(hl))
    for k, v in hdr.items():
        if isinstance(v, dict) and "shape" in v:
            out[k] = tuple(v["shape"])
    return out

from gguf import GGUFReader
r = GGUFReader(sys.argv[1])
g = {t.name: tuple(t.shape) for t in r.tensors}

st = {}
for i in (1, 2, 3, 4):
    try:
        st.update(st_keys(f"/root/autodl-tmp/g2b/models/e2b-original-mirror/model-0000{i}-of-00003.safetensors"))
    except FileNotFoundError:
        pass
print(f"ST tensors: {len(st)}  GGUF tensors: {len(g)}")

# 语言层对照（layer 0）
st_l = sorted(k for k in st if k.startswith("model.language_model.layers.0."))
gg_l = sorted(k for k in g if k.startswith("blk.0."))
print("\n=== HF layer0 (%d) ===" % len(st_l))
for k in st_l: print(" ", k, st[k])
print("\n=== GGUF blk.0 (%d) ===" % len(gg_l))
for k in gg_l: print(" ", k, g[k])
print("\n=== HF globals (non-layer) ===")
for k in sorted(st):
    if ".layers." not in k and ".vision_tower" not in k and ".audio_tower" not in k:
        print(" ", k, st[k])
print("\n=== GGUF globals ===")
for k in sorted(g):
    if not k.startswith(("blk.", "v.", "a.")):
        print(" ", k, g[k])
