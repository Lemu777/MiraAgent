#!/usr/bin/env python3
"""gen_seeds_A2.py — 从 cleaned/B 的 issue 文本与 cleaned/C 的任务生成「完整解答」型种子。
与 A1（issue→首个工具动作）互补：A2 要求教师给出根因分析 + 精确改动 + 验证清单，单轮可完成。
输出 seeds_A2.jsonl: [{id, task}]
"""
import json, re, hashlib, random

G = '/root/autodl-tmp/g2b'
ISSUE_RE = re.compile(r'<issue_description>(.*?)</issue_description>', re.S)
HARNESS_CUT = 'Follow these phases to resolve the issue'

INSTR = ('\n\nDeliver the complete solution in one answer: the root cause, the exact code changes '
         '(unified diff or full replacement functions), and a short verification checklist. '
         'Answer fully — do not output a plan, and do not output a single shell command.')


def clean_user(t):
    m = ISSUE_RE.search(t)
    if m:
        return m.group(1).strip()
    if HARNESS_CUT in t:
        t = t.split(HARNESS_CUT)[0]
    # 去掉测试床脚手架前言
    t = re.sub(r'<uploaded_files>.*?</uploaded_files>', '', t, flags=re.S)
    return t.strip()


def main():
    seen = set()
    out = []
    rng = random.Random(7)

    def add(task, tag):
        task = task.strip()
        if len(task) < 120 or len(task) > 6000:
            return
        h = hashlib.md5(task[:300].encode()).hexdigest()
        if h in seen:
            return
        seen.add(h)
        out.append({'id': f'a2_{tag}_{len(out)}', 'task': task + INSTR})

    with open(f'{G}/cleaned/B.jsonl', encoding='utf-8') as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            msgs = r.get('msgs') or []
            u = next((m for m in msgs if m.get('role') == 'user'), None)
            if not u:
                continue
            t = clean_user(u['content'])
            if t:
                add(t, 'b')
    nb = len(out)

    with open(f'{G}/cleaned/C.jsonl', encoding='utf-8') as f:
        rows = []
        for line in f:
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    rng.shuffle(rows)
    for r in rows[:1200]:
        msgs = r.get('msgs') or []
        u = next((m for m in msgs if m.get('role') == 'user'), None)
        if not u:
            continue
        add(clean_user(u['content']), 'c')

    rng.shuffle(out)
    with open(f'{G}/seeds_A2.jsonl', 'w', encoding='utf-8') as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(f'seeds_A2={len(out)} (from B={nb}, C={len(out) - nb})')


if __name__ == '__main__':
    main()
