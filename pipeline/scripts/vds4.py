import json
DDIR='/root/autodl-tmp/g2b/data'
raw=[json.loads(l) for i,l in enumerate(open(f'{DDIR}/sft_12m.jsonl')) if i<3]
from transformers import AutoTokenizer
tok=AutoTokenizer.from_pretrained('/root/autodl-tmp/g2b/models/e2b-original-mirror',trust_remote_code=True)
r=raw[0]; msgs=r['msgs']
print('msgs roles:',[m['role'] for m in msgs])
print('msg0 content[:80]:',msgs[0]['content'][:80])
out=tok.apply_chat_template(msgs,tokenize=True,add_generation_prompt=False,truncation=True,max_length=4096)
print('type:',type(out))
if isinstance(out,dict) or hasattr(out,'keys'):
    print('keys:',list(out.keys()))
    v=out['input_ids']
    print('input_ids type:',type(v),'len:',len(v))
    print('inner type:',type(v[0]) if v else None)
    print('first 30:',str(v[:30])[:200])
t=tok.apply_chat_template(msgs,tokenize=False,add_generation_prompt=False)
print('TEXT-RENDER len:',len(t) if isinstance(t,str) else type(t))
print('TEXT[:200]:',(t[:200] if isinstance(t,str) else str(t)[:200]))
print('VDS4-DONE')
