import gc, json, torch, transformers
from safetensors.torch import safe_open, save_file

D = '/root/autodl-tmp/g2b/models/flagship-12b-v2'
SRC = f'{D}/model.safetensors'
mt = transformers.Gemma4ForCausalLM.config_class.model_type

c = json.load(open(f'{D}/config.json'))
tc = dict(c['text_config'])
tc['architectures'] = ['Gemma4ForCausalLM']
tc['model_type'] = mt
tc['tie_word_embeddings'] = False
for k in ('eos_token_id', 'bos_token_id', 'pad_token_id'):
    if k in c and k not in tc:
        tc[k] = c[k]
json.dump(c, open(f'{D}/config.mm.bak.json', 'w'), indent=1)
json.dump(tc, open(f'{D}/config.json', 'w'), indent=1)
print('CONFIG-OK model_type=', mt, '| hidden=', tc.get('hidden_size'), '| vocab=', tc.get('vocab_size'))

keep, drop = {}, 0
with safe_open(SRC, framework='pt') as sf:
    for k in sf.keys():
        if k == '__metadata__':
            continue
        low = k.lower()
        if 'embed_audio' in low or 'embed_vision' in low or '.audio' in low or '.vision' in low or low.startswith(('audio_', 'vision_')):
            drop += 1
            continue
        nk = k
        if nk.startswith('model.language_model.'):
            nk = 'model.' + nk[len('model.language_model.'):]
        elif nk.startswith('language_model.'):
            nk = 'model.' + nk[len('language_model.'):]
        keep[nk] = k
print('KEEP', len(keep), 'DROP', drop)

tensors = {}
with safe_open(SRC, framework='pt') as sf:
    for nk, k in keep.items():
        tensors[nk] = sf.get_tensor(k).contiguous().to(torch.bfloat16)
emb = tensors.get('model.embed_tokens.weight')
assert emb is not None, 'NO-EMBED'
tensors['lm_head.weight'] = emb.clone().contiguous()
save_file(tensors, SRC, metadata={'format': 'pt'})
del tensors, emb
gc.collect()
print('SAVED single-file tensors=', len(keep) + 1)

from transformers import AutoModelForCausalLM, AutoTokenizer
m = AutoModelForCausalLM.from_pretrained(D, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True)
tok = AutoTokenizer.from_pretrained(D)
ids = tok('你好', return_tensors='pt')
with torch.no_grad():
    out = m(**ids)
top = out.logits[0, -1].topk(3).indices.tolist()
print('TOP3:', tok.convert_ids_to_tokens(top))
print('FLAGSHIP-FIX-OK', round(sum(p.numel() for p in m.parameters()) / 1e9, 2), 'B')
