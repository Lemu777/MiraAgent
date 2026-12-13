#!/usr/bin/env python3
"""verify_shards.py — 流式校验 safetensors 文件完整性（mmap 读头，RAM 安全）"""
import json, struct, sys, os

def check_st(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        raw = f.read(8)
        if len(raw) < 8:
            return f"BAD {path}: too small"
        hl = struct.unpack("<Q", raw)[0]
        if hl <= 0 or hl > 100 * 1024 * 1024:
            return f"BAD {path}: header_len {hl}"
        try:
            hdr = json.loads(f.read(hl))
        except Exception as e:
            return f"BAD {path}: header json {e}"
        offs = [v["data_offsets"][1] for v in hdr.values()
                if isinstance(v, dict) and "data_offsets" in v]
        if not offs:
            return f"BAD {path}: no tensors"
        end = max(offs)
        if end + 8 + hl != size:
            return f"BAD {path}: expected {end+8+hl} got {size}"
        return f"OK {path}: {len(offs)} tensors, {size>>30}G"

paths = sys.argv[1:]
for p in paths:
    print(check_st(p))
