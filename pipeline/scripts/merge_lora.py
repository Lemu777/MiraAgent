#!/usr/bin/env python3
"""merge_lora.py — 合并 LoRA adapter 到底座（bf16, CPU），供 GGUF 转换。
用法: merge_lora.py --base <dir> --adapter <dir> --out <dir>
兼容 transformers 4.x/5.x (dtype/torch_dtype) 与 Gemma4 多模态。
"""
import argparse, os, shutil, torch
from transformers import AutoTokenizer

ap = argparse.ArgumentParser()
ap.add_argument('--base', required=True)
ap.add_argument('--adapter', required=True)
ap.add_argument('--out', required=True)
a = ap.parse_args()

from transformers import AutoModelForCausalLM
classes = [AutoModelForCausalLM]
try:
    from transformers import AutoModelForImageTextToText as _A
    classes.append(_A)
except Exception:
    pass


def load(cls, path):
    for kw in ({'dtype': torch.bfloat16}, {'torch_dtype': torch.bfloat16}):
        try:
            return cls.from_pretrained(path, device_map='cpu', trust_remote_code=True, **kw)
        except TypeError:
            continue
    return cls.from_pretrained(path, device_map='cpu', trust_remote_code=True)


base = None
for cls in classes:
    try:
        base = load(cls, a.base)
        print('base via', cls.__name__, flush=True)
        break
    except Exception as e:
        print('fail', cls.__name__, str(e)[:150], flush=True)
assert base is not None, 'cannot load base'

from peft import PeftModel
m = PeftModel.from_pretrained(base, a.adapter)
m = m.merge_and_unload()
os.makedirs(a.out, exist_ok=True)
m.save_pretrained(a.out, max_shard_size='4GB', safe_serialization=True)
AutoTokenizer.from_pretrained(a.base, trust_remote_code=True).save_pretrained(a.out)
for f in ('processor_config.json', 'chat_template.jinja', 'generation_config.json',
          'special_tokens_map.json', 'added_tokens.json', 'preprocessor_config.json'):
    src = os.path.join(a.base, f)
    if os.path.exists(src):
        shutil.copyfile(src, os.path.join(a.out, f))
print('MERGED ->', a.out, flush=True)
