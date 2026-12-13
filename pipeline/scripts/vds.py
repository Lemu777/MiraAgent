import json, sys
DDIR='/root/autodl-tmp/g2b/data'
DINFO=json.load(open(f'{DDIR}/dataset_info.json'))
raw12=[]; raw30=[]
for i,l in enumerate(open(f'{DDIR}/sft_12m.jsonl')):
    if i>=20: break
    raw12.append(json.loads(l))
for i,l in enumerate(open(f'{DDIR}/sft_30m.jsonl')):
    if i>=20: break
    raw30.append(json.loads(l))
print('loaded 12m:',len(raw12),' 30m:',len(raw30))
from transformers import AutoTokenizer
tok=AutoTokenizer.from_pretrained('/root/autodl-tmp/g2b/models/<your-gemma-e2b-base-dir>',trust_remote_code=True)
def test(raw,tag):
    ok=fail=0
    for r in raw:
        msgs=r.get('msgs') or []
        try:
            ids=tok.apply_chat_template(msgs,tokenize=True,add_generation_prompt=False,truncation=True,max_length=4096)
            if isinstance(ids,dict): ids=ids['input_ids']
            if len(ids)>=8: ok+=1
            else:
                fail+=1
                if fail<=2: print(tag,'SHORT',len(ids))
        except Exception as e:
            fail+=1
            if fail<=2: print(tag,'EXC',repr(e)[:300])
    print(tag,'OK',ok,'FAIL',fail)
test(raw12,'12m'); test(raw30,'30m')
print('VDS-DONE')
