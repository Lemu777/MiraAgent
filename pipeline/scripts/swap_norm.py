#!/usr/bin/env python3
"""swap_norm.py — 在 GGUF 内交换 blk.N.ffn_norm.weight 与 blk.N.post_ffw_norm.weight 的数据块。
用于验证 gemma4 反解映射是否把 pre/post feedforward norm 弄反（两者 dtype/字节数必须一致）。
用法: swap_norm.py in.gguf out.gguf
"""
import sys, os, shutil
sys.path.insert(0, '/root/autodl-tmp/g2b/llama.cpp/gguf-py')
import gguf

src, dst = sys.argv[1], sys.argv[2]
r = gguf.GGUFReader(src)
info = {t.name: t for t in r.tensors}
base = r.data_offset
pairs = []
for i in range(200):
    a, b = f'blk.{i}.ffn_norm.weight', f'blk.{i}.post_ffw_norm.weight'
    if a not in info or b not in info:
        break
    ta, tb = info[a], info[b]
    pairs.append((ta.data_offset + base, tb.data_offset + base,
                  os.path.getsize(src) and int(ta.n_bytes), int(tb.n_bytes)))
print('pairs', len(pairs))
for o1, o2, n1, n2 in pairs:
    if n1 != n2:
        raise SystemExit(f'size mismatch {n1} {n2}')
del r, info
shutil.copyfile(src, dst)
c = 0
with open(dst, 'r+b') as f:
    for o1, o2, n1, _ in pairs:
        f.seek(o1); a = f.read(n1)
        f.seek(o2); b = f.read(n1)
        f.seek(o1); f.write(b)
        f.seek(o2); f.write(a)
        c += 1
print('swapped', c, '->', dst)
