import glob, json, os, re, shutil
G = '/root/autodl-tmp/g2b'
NAME = {'train_sft.yaml': 'e2ba', 'train_sft_e2bb.yaml': 'e2bb', 'train_sft_4b.yaml': '4b',
        'train_sft_9b.yaml': '9b', 'train_sft_flagship12b.yaml': '12b'}
for cfg in glob.glob(f'{G}/configs/train_sft*.yaml'):
    base = os.path.basename(cfg)
    name = NAME.get(base)
    if not name:
        continue
    txt = open(cfg).read()
    m = re.search(r'output_dir:\s*(\S+)', txt)
    if not m:
        continue
    ad = m.group(1)
    if not os.path.isdir(ad):
        print('NO-DIR', name, ad)
        continue
    cands = glob.glob(f'{ad}/trainer_log*.jsonl')
    dst = f'{G}/logs/loss_{name}.jsonl'
    if cands and not os.path.exists(dst):
        shutil.copy(max(cands, key=os.path.getmtime), dst)
        print('LOSS-COPY', name, len(cands))
    elif cands:
        print('HAS', name)
    else:
        print('NO-LOG', name, os.listdir(ad)[:8])
