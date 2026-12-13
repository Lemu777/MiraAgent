#!/usr/bin/env python3
"""build_sft.py v3 — 清洗产物 + 教师合成 → data/sft_all.jsonl 与 data/sft_q17.jsonl
相对 v2 的唯一变化：内置 LF sharegpt 硬约束规整（tool→user 包裹、同角色合并、system 并入首 user、
偶数且 user/assistant 严格交替），不合法样本直接弃用 —— 取代独立的 fix_msgs 全量重写。
配比: A15 B20 C12 D17 E8 G7 H6.5 I6.5 (%)；F 废弃（SVG-Stack 无指令对）
"""
import json, os, random, argparse, re, hashlib
from collections import defaultdict

G = '/root/autodl-tmp/g2b'
RATIO = {'A': 15, 'B': 20, 'C': 12, 'D': 17, 'E': 8, 'G': 7, 'H': 6.5, 'I': 6.5}
RATIO_Q17 = {'A': 12, 'B': 20, 'C': 15, 'D': 10, 'E': 6, 'G': 17, 'H': 10, 'I': 10}
WRAP = {'tool': 'tool_response', 'observation': 'tool_response', 'function': 'tool_call_result'}


# ---------- 去重（泛化硬门禁）：exact 全对话 + near-dup 首 user 指令 6-gram MinHash LSH ----------
def _norm(t):
    return re.sub(r'\s+', ' ', t).strip().lower()


def _exkey(msgs):
    return hashlib.md5('\x1e'.join(f"{m['role']}:{m['content']}" for m in msgs).encode()).hexdigest()


def _ngrams(t, k=6, maxw=120):
    ws = _norm(t).split()[:maxw]
    return {' '.join(ws[i:i + k]) for i in range(len(ws) - k + 1)}


def _fp(t, n=16):
    shs = _ngrams(t)
    if not shs:
        return None
    return tuple(min(int.from_bytes(hashlib.md5(f'{i}\x1f{s}'.encode()).digest()[:6], 'little') for s in shs) for i in range(n))


def _jac(a, b):
    sa, sb = _ngrams(a), _ngrams(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def dedup(records, near_thresh=0.6):
    seen, stage1 = set(), []
    for r in records:
        k = _exkey(r['msgs'])
        if k in seen:
            continue
        seen.add(k)
        stage1.append(r)
    NH, ROW = 16, 4
    bands = [defaultdict(list) for _ in range(NH // ROW)]
    texts, kept = [], []
    for r in stage1:
        fu = next((m['content'] for m in r['msgs'] if m['role'] == 'user'), '')
        fp = _fp(fu)
        dup = False
        if fp:
            for b in range(NH // ROW):
                bk = fp[b * ROW:(b + 1) * ROW]
                for j in bands[b].get(bk, ()):
                    if _jac(texts[j], fu) > near_thresh:
                        dup = True
                        break
                if dup:
                    break
            if not dup:
                for b in range(NH // ROW):
                    bands[b].setdefault(fp[b * ROW:(b + 1) * ROW], []).append(len(texts))
                texts.append(fu)
                kept.append(r)
        else:
            kept.append(r)
    return kept


def est_ntok(s):
    return max(1, int(len(s) / 3.2))


def lf_fix(msgs):
    out = []
    for m in msgs:
        if not isinstance(m, dict):
            continue
        r = m.get('role')
        c = m.get('content', '')
        if not isinstance(c, str):
            c = json.dumps(c, ensure_ascii=False)
        if r in WRAP:
            tag = WRAP[r]
            r = 'user'
            c = f'<{tag}>\n{c}\n</{tag}>'
        elif r not in ('user', 'assistant', 'system'):
            return None
        if out and out[-1]['role'] == r:
            out[-1]['content'] += '\n\n' + c
        else:
            out.append({'role': r, 'content': c})
    if out and out[0]['role'] == 'system':
        sysc = out.pop(0)['content']
        if out and out[0]['role'] == 'user':
            out[0]['content'] = sysc + '\n\n' + out[0]['content']
        else:
            return None
    while out and out[0]['role'] != 'user':
        out.pop(0)
    while out and out[-1]['role'] != 'assistant':
        out.pop()
    if len(out) % 2 != 0:
        out.pop()
    if len(out) < 2:
        return None
    for i, m in enumerate(out):
        if m['role'] != ('user' if i % 2 == 0 else 'assistant'):
            return None
    return out


def mix(ratio, budget, seed, tag):
    rng = random.Random(seed)
    out = open(f'{G}/data/{tag}.jsonl', 'w', encoding='utf-8')
    report = {}
    total_tok = 0
    picked = []  # 全局池：写盘前统一跨轨去重
    for tr, pct in ratio.items():
        cap = budget * pct / 100
        cands = []
        p = f'{G}/cleaned_synth/{tr}.jsonl' if tr in ('A', 'H', 'I') else f'{G}/cleaned/{tr}.jsonl'
        if os.path.exists(p):
            with open(p, encoding='utf-8') as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except Exception:
                        continue
                    m = lf_fix(r.get('msgs') or [])
                    if not m:
                        continue
                    r['msgs'] = m
                    r['ntok'] = sum(est_ntok(x['content']) + 8 for x in m)
                    cands.append(r)
        cands = dedup(cands)  # 轨内去重后再采样，避免重复样本吃掉预算
        rng.shuffle(cands)
        got, tok = [], 0
        for r in cands:
            t = r['ntok']
            if tok + t > cap and got:
                continue
            got.append(r)
            tok += t
            if tok >= cap:
                break
        report[tr] = {'n': len(got), 'tok': tok, 'cap': int(cap), 'cand': len(cands)}
        picked.extend(got)
        print(tag, tr, report[tr], flush=True)
    n0 = len(picked)
    picked = dedup(picked)  # 跨轨兜底去重
    dropped = n0 - len(picked)
    for r in picked:
        out.write(json.dumps(r, ensure_ascii=False) + '\n')
    total_tok = sum(r['ntok'] for r in picked)
    out.close()
    print(tag, 'TOTAL', total_tok, 'cross_dropped', dropped, flush=True)
    report['_cross_dropped'] = dropped
    report['_total_tok'] = total_tok
    json.dump(report, open(f'{G}/stats/build_sft_report_{tag}.json', 'w'), indent=1)
    return total_tok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget', type=float, default=30_000_000)
    ap.add_argument('--budget-q17', type=float, default=12_000_000)
    args = ap.parse_args()
    t1 = mix(RATIO, args.budget, 42, 'sft_all')
    t2 = mix(RATIO_Q17, args.budget_q17, 43, 'sft_q17')
    json.dump({'sft_all': t1, 'sft_q17': t2}, open(f'{G}/stats/build_sft_totals.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
