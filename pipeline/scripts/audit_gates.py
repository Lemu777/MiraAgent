#!/usr/bin/env python3
"""CPU 门禁审计（8 道中的 CPU 4 道）：
  门1 格式乱码 / 门2 语种 / 门7 PII密钥 / 门8 术语黑名单
输入 cleaned/*.jsonl -> stats/audit.json；淘汰不删行，记 verdict 字段到 cleaned_audit/<tr>.jsonl
用法: python3 audit_gates.py [B,C,D,E,F,G]
"""
import json, os, re, sys
from collections import Counter

OUT = 'cleaned_audit'; STATS = 'stats'
BLOCKLIST_FILE = 'configs/blocklist.txt'

PII_RES = [
    (r'[\w.+-]+@[\w-]+\.[\w.]{2,}', 'email'),
    (r'\b(?:\+?86[- ]?)?1[3-9]\d{9}\b', 'phone_cn'),
    (r'\b(?:\d[ -]?){13,16}\b', 'card_like'),
    (r'sk-[A-Za-z0-9_\-]{20,}', 'api_key'),
    (r'AKIA[0-9A-Z]{16}', 'aws_key'),
    (r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----', 'private_key'),
    (r'ghp_[A-Za-z0-9]{30,}|gho_[A-Za-z0-9]{30,}', 'github_token'),
    (r'xox[baprs]-[A-Za-z0-9\-]{10,}', 'slack_token'),
]

def load_blocklist():
    pats = []
    if os.path.exists(BLOCKLIST_FILE):
        for line in open(BLOCKLIST_FILE, encoding='utf-8'):
            line = line.strip()
            if line and not line.startswith('#'): pats.append(line)
    return pats

def garbled_ratio(t):
    if not t: return 1.0
    bad = sum(1 for ch in t if ord(ch) == 0xFFFD)
    return bad / len(t)

def audit_track(tr, block_pats):
    src = f'cleaned/{tr}.jsonl'
    if not os.path.exists(src): return None
    os.makedirs(OUT, exist_ok=True)
    stats = Counter(); out = open(f'{OUT}/{tr}.jsonl', 'w', encoding='utf-8')
    with open(src, encoding='utf-8') as f:
        for line in f:
            stats['total'] += 1
            r = json.loads(line)
            text = '\n'.join(m.get('content', '') for m in r['msgs'])
            verdicts = []
            # 门1 格式
            if garbled_ratio(text) > 0.005: verdicts.append('garbled')
            ctrl = sum(1 for ch in text if ord(ch) < 9)
            if ctrl > 20: verdicts.append('ctrl_chars')
            # 门2 语种（clean 已标 lang；mix 且中文占比 <5% 且英文 <30% = 异味）
            if r['lang'] == 'mix' and tr in ('D', 'E'): verdicts.append('lang_mix_D_E')
            # 门7 PII
            for pat, name in PII_RES:
                if re.search(pat, text): verdicts.append(f'pii_{name}'); break
            # 门8 术语黑名单
            low = text.lower()
            hit = next((p for p in block_pats if p.lower() in low), None)
            if hit: verdicts.append(f'term_{hit[:24]}')
            if verdicts:
                stats['drop_' + verdicts[0]] += 1
                r['verdict'] = verdicts
                out.write(json.dumps(r, ensure_ascii=False) + '\n')
                stats['dropped'] += 1
            else:
                stats['pass'] += 1
    out.close()
    return dict(stats)

def main():
    tracks = sys.argv[1].split(',') if len(sys.argv) > 1 else ['B', 'C', 'D', 'E', 'F', 'G']
    block_pats = load_blocklist()
    report = {}
    for tr in tracks:
        s = audit_track(tr, block_pats)
        if s: report[tr] = s; print(tr, s)
    with open(f'{STATS}/audit.json', 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

if __name__ == '__main__':
    main()
