#!/usr/bin/env python3
"""A 轨任务池：从 B(轨迹)/C(编码) 抽真实任务描述，供 GPU 阶段教师
  A1 全合成（以任务为种子）/ A2 思维改写（借真实任务补 thinking）。
输入 cleaned_audit/{B,C}.jsonl -> pool_A.jsonl {id, src_track, task, domain}
抽法: 每轨迹取首条 user 消息（任务陈述），去重+长度过滤，按 source 分层均匀。
目标池 ~90K（A1+A2 各 45K 的种子池）。
"""
import json, os, re, sys, hashlib, random
from collections import defaultdict
G = '/root/autodl-tmp/g2b'

MIN_CH = 50; MAX_CH = 2500; POOL_GOAL = 90_000

DOMAIN_HINTS = [
    ('swe', re.compile(r'fix|bug|error|fail|test|issue|patch', re.I)),
    ('refactor', re.compile(r'refactor|rewrite|clean|migrat', re.I)),
    ('feature', re.compile(r'implement|add|support|feature|create', re.I)),
]

def domain_of(t):
    for name, pat in DOMAIN_HINTS:
        if pat.search(t[:400]): return name
    return 'misc'

def main():
    rng = random.Random(42)
    per_src_cap = defaultdict(int)
    pool = []
    seen = set()
    for tr, weight in (('B', 0.7), ('C', 0.3)):
        path = f'{G}/cleaned/{tr}.jsonl'
        if not os.path.exists(path): print(f'skip {tr}: no file'); continue
        cand = []
        for line in open(path, encoding='utf-8'):
            r = json.loads(line)
            if 'verdict' in r: continue
            users = [m['content'] for m in r['msgs'] if m['role'] == 'user']
            if not users: continue
            t = users[0].strip()
            if not (MIN_CH <= len(t) <= MAX_CH): continue
            k = hashlib.md5(t[:400].encode()).hexdigest()
            if k in seen: continue
            seen.add(k)
            cand.append({'id': r['id'], 'src_track': tr, 'src': r['source'],
                         'task': t[:2000], 'domain': domain_of(t)})
        rng.shuffle(cand)
        pool += cand
    # 分层截断到目标池
    if len(pool) > POOL_GOAL:
        by_src = defaultdict(list)
        for r in pool: by_src[r['src']].append(r)
        ratio = POOL_GOAL / len(pool)
        pool = []
        for src, rows in by_src.items():
            pool += rows[:max(1, int(len(rows) * ratio))]
    with open(f'{G}/pool_A.jsonl', 'w', encoding='utf-8') as f:
        for r in pool: f.write(json.dumps(r, ensure_ascii=False) + '\n')
    dom = defaultdict(int)
    for r in pool: dom[r['domain']] += 1
    print(f'pool_A: {len(pool)} tasks, domains={dict(dom)}')

if __name__ == '__main__':
    main()
