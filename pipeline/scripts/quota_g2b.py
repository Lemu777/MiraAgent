#!/usr/bin/env python3
"""9 轨配比报告：cleaned+audit 通过量 vs 目标配额（plan-draft.md §2，1.5B tokens 预算）。
输出 stats/quota_report.json + stdout 表。纯报告不抽样（抽样在 GPU 前配比确认后执行）。
"""
import json, os, sys
from collections import Counter

# 目标配比 (占比%, tokens) — A/H/I 为 GPU 合成轨，CPU 阶段只报 B-G 现状
TARGET = {
    'A': (28, 420_000_000, 'teacher-synth (A1+A2)'),
    'B': (18, 270_000_000, 'Trajector+SWE-smith+SWE-Zero'),
    'C': (12, 180_000_000, 'CoderForge filtered_reward1'),
    'D': (14, 210_000_000, 'Nemotron-PT-v2'),
    'E': (8, 120_000_000, 'OpenThoughts3'),
    'F': (6, 90_000_000, 'SVG-Stack 渲染回验子集'),
    'G': (5, 75_000_000, 'xlam+ToolACE'),
    'H': (4, 60_000_000, 'teacher-synth 零拒答'),
    'I': (5, 75_000_000, 'teacher-synth 风味锚定'),
}

def main():
    report = {}
    for tr in sorted(TARGET):
        pct, tok_goal, desc = TARGET[tr]
        n = 0; ntok = 0; srcs = Counter()
        path = f'cleaned_audit/{tr}.jsonl'
        src = f'cleaned/{tr}.jsonl'
        use = path if os.path.exists(path) else src
        if os.path.exists(use):
            for line in open(use, encoding='utf-8'):
                r = json.loads(line)
                if 'verdict' in r: continue  # audit 淘汰
                n += 1; ntok += r.get('ntok', 0)
                srcs[r['source'].rsplit('/', 1)[-1].replace('__', '')] += 1
        cov = round(ntok / tok_goal * 100, 1) if tok_goal else 0
        report[tr] = {'desc': desc, 'target_pct': pct, 'target_tokens': tok_goal,
                      'have_n': n, 'have_tokens': ntok, 'coverage_pct': cov,
                      'by_source': dict(srcs.most_common(8))}
        flag = 'OK' if cov >= 100 else ('GPU合成' if tr in ('A', 'H', 'I') else 'GAP')
        print(f"{tr} {desc[:28]:30} target={tok_goal/1e6:>5.0f}M have={ntok/1e6:>6.1f}M ({n}条) cov={cov:>6.1f}% {flag}")
    with open('stats/quota_report.json', 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

if __name__ == '__main__':
    main()
