#!/usr/bin/env python3
"""train_lora_plain.py — 不依赖 LLaMA-Factory 的 LoRA SFT 兜底训练器
读取 LF 风格 yaml 的关键字段, 输出与 LF 相同结构的 adapter 目录。
用法: train_lora_plain.py <cfg.yaml>
"""
import json, math, os, sys

import torch
import yaml
from datasets import Dataset
from peft import LoraConfig, get_peft_model
from transformers import (AutoModelForCausalLM, AutoTokenizer, Trainer,
                          TrainingArguments)

try:
    from transformers import AutoModelForImageTextToText as AutoMM
except Exception:
    AutoMM = None

cfg = yaml.safe_load(open(sys.argv[1], encoding='utf-8'))
BASE = cfg['model_name_or_path']
DS = cfg['dataset']
DDIR = cfg.get('dataset_dir', '/root/autodl-tmp/g2b/data')
CUT = int(cfg.get('cutoff_len', 4096))
OUT = cfg['output_dir']
TA = dict(
    output_dir=OUT, per_device_train_batch_size=int(cfg.get('per_device_train_batch_size', 1)),
    gradient_accumulation_steps=int(cfg.get('gradient_accumulation_steps', 32)),
    learning_rate=float(cfg.get('learning_rate', 5e-5)),
    num_train_epochs=float(cfg.get('num_train_epochs', 2)),
    lr_scheduler_type=cfg.get('lr_scheduler_type', 'cosine'),
    warmup_ratio=float(cfg.get('warmup_ratio', 0.03)),
    logging_steps=int(cfg.get('logging_steps', 20)), save_strategy='steps',
    save_steps=int(cfg.get('save_steps', 800)), save_total_limit=int(cfg.get('save_total_limit', 2)),
    bf16=os.environ.get('PLAIN_BF16', '1') == '1', gradient_checkpointing=True, report_to='none',
    remove_unused_columns=False, ddp_find_unused_parameters=False,
)

DINFO = json.load(open(f'{DDIR}/dataset_info.json'))
fname = DINFO[DS]['file_name']
raw = [json.loads(l) for l in open(f'{DDIR}/{fname}', encoding='utf-8')]
print(f'[{DS}] samples={len(raw)}', flush=True)

tok = AutoTokenizer.from_pretrained(BASE, trust_remote_code=True)
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
tok.padding_side = 'right'

def to_ids(rec):
    msgs = []
    for m in rec.get('msgs') or rec.get('messages') or []:
        c = m.get('content')
        msgs.append({'role': m['role'], 'content': c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)})
    try:
        ids = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=False,
                                      truncation=True, max_length=CUT)
    except Exception:
        txt = '\n\n'.join(f"{m['role']}: {m['content']}" for m in msgs)
        ids = tok(txt, truncation=True, max_length=CUT)['input_ids']
    if isinstance(ids, dict) or hasattr(ids, 'keys'):
        ids = ids['input_ids']
    if isinstance(ids[0], list):
        ids = ids[0]
    if len(ids) < 8:
        return None
    return {'input_ids': ids, 'attention_mask': [1] * len(ids), 'labels': list(ids)}

ds = Dataset.from_list([r for r in (to_ids(x) for x in raw) if r])
print('tokenized', len(ds), flush=True)

mk = AutoModelForCausalLM
if AutoMM is not None:
    try:
        model = AutoMM.from_pretrained(BASE, dtype=torch.bfloat16, trust_remote_code=True)
        mk = AutoMM
    except Exception as e:
        print('MM load fail, fallback LLM:', str(e)[:120], flush=True)
        model = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.bfloat16, trust_remote_code=True)
else:
    model = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.bfloat16, trust_remote_code=True)
print('base via', mk.__name__, flush=True)
model.config.use_cache = False

lc = LoraConfig(r=int(cfg.get('lora_rank', 64)), lora_alpha=int(cfg.get('lora_alpha', 128)),
                lora_dropout=float(cfg.get('lora_dropout', 0.05)), bias='none',
                task_type='CAUSAL_LM', target_modules='all-linear')
model = get_peft_model(model, lc)
model.print_trainable_parameters()


def collate(batch):
    ml = max(len(b['input_ids']) for b in batch)
    ids = torch.tensor([[tok.pad_token_id] * (ml - len(b['input_ids'])) + b['input_ids'] for b in batch])
    am = torch.tensor([b['attention_mask'] for b in batch]) if ml == len(batch[0]['input_ids']) else None
    if am is None:
        am = torch.tensor([[0] * (ml - len(b['input_ids'])) + b['attention_mask'] for b in batch])
    lb = torch.tensor([[-100] * (ml - len(b['input_ids'])) + b['labels'] for b in batch])
    return {'input_ids': ids, 'attention_mask': am, 'labels': lb}


trainer = Trainer(model=model, args=TrainingArguments(**TA), train_dataset=ds, data_collator=collate)
trainer.train()
model.save_pretrained(OUT)
tok.save_pretrained(OUT)
json.dump({'base': BASE, 'dataset': DS, 'final_loss': (trainer.state.log_history[-1] or {}).get('loss')},
          open(f'{OUT}/train_summary.json', 'w'), indent=1)
with open(f'{os.path.dirname(OUT)}/trainer_log_{os.path.basename(OUT)}.jsonl', 'w') as f:
    for r in trainer.state.log_history:
        f.write(json.dumps(r) + '\n')
print('PLAIN-TRAIN-OK', OUT, flush=True)
