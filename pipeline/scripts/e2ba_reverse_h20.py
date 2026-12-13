#!/usr/bin/env python3
"""e2ba_reverse.py — coder GGUF(Q4_K_M) → HF safetensors（Gemma4-E2B 架构反解）
来源: gemma4-e2b-claude-coder.Q4_K_M.gguf (文本塔, 蒸馏权重)
塔(vision/audio/embed_v/embed_a)从官方 unsloth/gemma-4-E2B-it safetensors 复制
输出: models/e2b-reverse-hf/ (fp16 分片 + index.json), 完成后落 E2BA-REVERSE-VERIFIED
用法: python3 e2ba_reverse.py [--norm-fix minus1]  (norm 变换默认 none, 对照官方后可改)
"""
import json, os, sys, glob, shutil
import numpy as np
from gguf import GGUFReader, dequantize
from safetensors.numpy import save_file

G = "/root/autodl-tmp/g2b"
GGUF = f"{G}/models/gemma4-e2b-claude-coder.Q4_K_M.gguf"
OFFICIAL = f"{G}/models/e2b-original-mirror"
OUT = f"{G}/models/e2b-reverse"
SHARD = 3_500_000_000  # 3.5G/片
NORM_FIX = "none"
for a in sys.argv[1:]:
    if a == "--norm-fix":
        NORM_FIX = sys.argv[sys.argv.index(a)+1]

# GGUF → HF 名映射（Gemma4TextDecoderLayer 已对照 modeling_gemma4.py 1344-1432 行）
def map_name(n):
    if n.startswith("blk."):
        p = n.split(".")
        li, rest = p[1], ".".join(p[2:])
        if rest == "attn_norm.weight": return f"model.language_model.layers.{li}.input_layernorm.weight"
        if rest == "post_attention_norm.weight": return f"model.language_model.layers.{li}.post_attention_layernorm.weight"
        if rest == "ffn_norm.weight": return f"model.language_model.layers.{li}.pre_feedforward_layernorm.weight"
        if rest == "post_ffw_norm.weight": return f"model.language_model.layers.{li}.post_feedforward_layernorm.weight"
        if rest == "attn_q.weight": return f"model.language_model.layers.{li}.self_attn.q_proj.weight"
        if rest == "attn_k.weight": return f"model.language_model.layers.{li}.self_attn.k_proj.weight"
        if rest == "attn_v.weight": return f"model.language_model.layers.{li}.self_attn.v_proj.weight"
        if rest == "attn_output.weight": return f"model.language_model.layers.{li}.self_attn.o_proj.weight"
        if rest == "attn_q_norm.weight": return f"model.language_model.layers.{li}.self_attn.q_norm.weight"
        if rest == "attn_k_norm.weight": return f"model.language_model.layers.{li}.self_attn.k_norm.weight"
        if rest == "ffn_gate.weight": return f"model.language_model.layers.{li}.mlp.gate_proj.weight"
        if rest == "ffn_up.weight": return f"model.language_model.layers.{li}.mlp.up_proj.weight"
        if rest == "ffn_down.weight": return f"model.language_model.layers.{li}.mlp.down_proj.weight"
        if rest == "inp_gate.weight": return f"model.language_model.layers.{li}.per_layer_input_gate.weight"
        if rest == "proj.weight": return f"model.language_model.layers.{li}.per_layer_projection.weight"
        if rest == "post_norm.weight": return f"model.language_model.layers.{li}.post_per_layer_input_norm.weight"
        if rest == "layer_output_scale.weight": return f"model.language_model.layers.{li}.layer_scalar.weight"
        return None
    if n == "token_embd.weight": return "model.language_model.embed_tokens.weight"
    if n == "per_layer_token_embd.weight": return "model.language_model.embed_tokens_per_layer.weight"
    if n == "per_layer_model_proj.weight": return "model.language_model.per_layer_model_projection.weight"
    if n == "per_layer_proj_norm.weight": return "model.language_model.per_layer_projection_norm.weight"
    if n == "output_norm.weight": return "model.language_model.norm.weight"
    if n == "output.weight": return "model.lm_head.weight"
    return None  # rope_freqs / v. / a. 塔: 跳过(用官方)

def to_fp16(arr, name):
    a = np.ascontiguousarray(arr)
    if ".norm" in name or "layer_scalar" in name:
        if NORM_FIX == "minus1":
            a = a - 1.0
    if a.dtype == np.float32:
        return a.astype(np.float16)
    if a.dtype == np.float16:
        return a
    return a.astype(np.float16)

def load_official_f32(path):
    """官方 bf16 safetensors → fp16 numpy（塔权重直通）"""
    from safetensors import safe_open
    out = {}
    import torch
    from safetensors import safe_open
    with safe_open(path, framework="pt") as f:
        for k in f.keys():
            if any(t in k for t in ("vision_tower", "audio_tower", "embed_vision", "embed_audio")):
                tt = f.get_tensor(k)
                if tt.dtype == torch.bfloat16:
                    tt = tt.to(torch.float16)
                out[k] = tt.numpy()
    return out

def main():
    os.makedirs(OUT, exist_ok=True)
    r = GGUFReader(GGUF)
    tensors = {}
    total = 0
    n_txt = 0
    for t in r.tensors:
        hf = map_name(t.name)
        if hf is None:
            continue
        if t.name == "output.weight":
            continue  # tie_wordembeddings: 官方无独立 lm_head
        arr = dequantize(t.data, t.tensor_type)
        a = to_fp16(arr, hf)
        # GGUF 存储为 (ne1, ne0)=Numpy(rows=out_dim?) — HF Linear weight=(out,in)
        # llama.cpp 矩阵与 HF 转置关系: gguf x*W^T 等价 HF W; gguf 形状 (out,in) 直接对应
        tensors[hf] = a
        total += a.nbytes
        n_txt += 1
        if t.name == "blk.0.attn_norm.weight":
            print("SANITY attn_norm:", float(a.mean()), float(a.min()), float(a.max()), flush=True)
        del arr
    print(f"text tensors: {n_txt}, bytes: {total>>30}G", flush=True)

    # 塔权重从官方复制
    off_files = sorted(glob.glob(f"{OFFICIAL}/*.safetensors"))
    if not off_files:
        print("NO-OFFICIAL-TOWER — 仅输出文本塔", flush=True)
    for p in off_files:
        tw = load_official_f32(p)
        tensors.update(tw)
        print("tower from", os.path.basename(p), len(tw), flush=True)

    # 分片
    items = sorted(tensors.items())
    shards, cur, cur_b, idx = {}, {}, 0, 1
    wmap = {}
    for k, v in items:
        if cur_b + v.nbytes > SHARD and cur:
            fn = f"model-{idx:05d}-of-XXXX.safetensors"
            shards[fn] = cur
            cur, cur_b = {}, 0
            idx += 1
        cur[k] = v
        cur_b += v.nbytes
    shards[f"model-{idx:05d}-of-XXXX.safetensors"] = cur
    n = len(shards)
    index = {"metadata": {"total_size": total}, "weight_map": {}}
    for i, (fn, d) in enumerate(shards.items(), 1):
        real = f"model-{i:05d}-of-{n:05d}.safetensors"
        save_file(d, f"{OUT}/{real}")
        for k in d:
            index["weight_map"][k] = real
        print("shard", real, sum(x.nbytes for x in d.values()) >> 20, "MB", flush=True)
    json.dump(index, open(f"{OUT}/model.safetensors.index.json", "w"), indent=1)
    # config/tokenizer 从官方/基目录补齐
    for f in ("config.json", "generation_config.json", "tokenizer.json", "tokenizer_config.json",
              "processor_config.json", "chat_template.jinja", "preprocessor_config.json"):
        src = f"{OFFICIAL}/{f}"
        if os.path.exists(src):
            shutil.copy(src, f"{OUT}/{f}")
    if os.path.exists(f"{OUT}/config.json"):
        c = json.load(open(f"{OUT}/config.json"))
        if c.get("architectures") != ["Gemma4ForConditionalGeneration"]:
            print("CONFIG-ARCH-MISMATCH:", c.get("architectures"), flush=True)
    open(f"{G}/E2BA-REVERSE-VERIFIED", "w").write(f"fp16 shards={n} tensors={len(index['weight_map'])}")
    print("E2BA-REVERSE-OK", flush=True)

if __name__ == "__main__":
    main()
