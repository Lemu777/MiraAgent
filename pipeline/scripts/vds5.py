import json
DDIR='/root/autodl-tmp/g2b/data'
raw=[json.loads(l) for i,l in enumerate(open(f'{DDIR}/sft_12m.jsonl')) if i<20]
from transformers import AutoTokenizer
for name,path in [('e2b-mirror','/root/autodl-tmp/g2b/models/e2b-original-mirror'),
                  ('mimo9b','/root/autodl-tmp/g2b/models/mimo-9b-heretic'),
                  ('acpm4b','/root/autodl-tmp/g2b/models/AgentCPM-Explore'),
                  ('flagship12b','/root/autodl-tmp/g2b/models/flagship-12b-v2')]:
    tok=AutoTokenizer.from_pretrained(path,trust_remote_code=True)
    ok=fail=exc=0; err=''
    for r in raw:
        msgs=r.get('msgs') or []
        try:
            ids=tok.apply_chat_template(msgs,tokenize=True,add_generation_prompt=False,truncation=True,max_length=4096)
            if isinstance(ids,dict) or hasattr(ids,'keys'): ids=ids['input_ids']
            if isinstance(ids[0],list): ids=ids[0]
            if len(ids)>=8: ok+=1
            else: fail+=1
        except Exception as e:
            exc+=1
            if not err: err=repr(e)[:100]
    print(name,'OK',ok,'SHORT',fail,'EXC',exc,err)
print('VDS5-DONE')
