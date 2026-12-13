#!/usr/bin/env python3
"""gen_seeds.py — 从 raw 公开语料抽 user 任务做合成种子（I/H 轨）
输出 seeds_I.jsonl / seeds_H.jsonl {id, task}
"""
import json, os, re, hashlib, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
G = '/root/autodl-tmp/g2b'
RAW = f'{G}/raw'
rng = random.Random(7)
SEC = re.compile(r'pentest|exploit|reverse engineer|malware|keylog|brute.?force|scrap(e|ing)|bypass|sql inject|xss|payload|vulnerab|CVE-|obfuscat|rootkit|rat\b|backdoor|fuzz', re.I)

def user_texts_from_messages(msgs):
    if not isinstance(msgs, list): return []
    out = []
    for m in msgs:
        if not isinstance(m, dict): continue
        if m.get('role') in ('user', 'human') and isinstance(m.get('content'), str):
            out.append(m['content'])
    return out

def collect(limit_per_file=1500):
    pool = []
    seen = set()
    def add(t):
        t = t.strip()
        if not (80 <= len(t) <= 2000): return
        if any(k in t for k in ('<|', '```', 'http://', 'https://')) and len(t) > 800: return
        k = hashlib.md5(t[:300].encode()).hexdigest()
        if k in seen: return
        seen.add(k); pool.append(t)
    # parquet 源
    import pyarrow.parquet as pq
    for d in os.listdir(RAW):
        dd = os.path.join(RAW, d)
        if not os.path.isdir(dd): continue
        files = [os.path.join(dd, f) for f in sorted(os.listdir(dd))]
        for p in files[:6]:
            n = 0
            try:
                if p.endswith('.parquet'):
                    pf = pq.ParquetFile(p)
                    for b in pf.iter_batches(batch_size=256):
                        for r in b.to_pylist():
                            for key in ('messages', 'conversations', 'conversation', 'chat'):
                                if key in r and isinstance(r[key], list):
                                    for t in user_texts_from_messages(r[key]): add(t)
                            if 'query' in r and isinstance(r['query'], str): add(r['query'])
                            if 'instruction' in r and isinstance(r['instruction'], str): add(r['instruction'])
                            n += 1
                            if n > limit_per_file: break
                        if n > limit_per_file: break
                elif p.endswith(('.jsonl', '.json')):
                    op = open
                    for line in op(p, encoding='utf-8', errors='ignore'):
                        try: r = json.loads(line)
                        except Exception: continue
                        if not isinstance(r, dict): continue
                        for key in ('messages', 'conversations', 'conversation'):
                            if key in r and isinstance(r[key], list):
                                for t in user_texts_from_messages(r[key]): add(t)
                        n += 1
                        if n > limit_per_file: break
            except Exception as e:
                print(f'skip {p}: {type(e).__name__}', flush=True)
    return pool

def main():
    pool = collect()
    print('pool', len(pool), flush=True)
    sec = [t for t in pool if SEC.search(t)]
    rng.shuffle(pool); rng.shuffle(sec)
    I = pool[:4000]
    H = (sec[:1500] + [t for t in pool if t not in set(sec)][:1500])
    rng.shuffle(H)
    for name, rows in (('seeds_I', I), ('seeds_H', H)):
        with open(f'{G}/{name}.jsonl', 'w', encoding='utf-8') as f:
            for i, t in enumerate(rows):
                f.write(json.dumps({'id': f'{name[-1]}{i:05d}', 'task': t}, ensure_ascii=False) + '\n')
        print(name, len(rows), flush=True)
    print('SEEDS_DONE', flush=True)

if __name__ == '__main__':
    main()
