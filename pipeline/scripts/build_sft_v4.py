#!/usr/bin/env python3
"""build_sft_v4.py — 终审版数据构建（v2 配比 + W/K/L/M 新轨 + 去重 + 门禁）
配比30M/12M同构: J38 B8 C10 D6 E4 Gw4 A8 Gs4 H4 I2 W1_0.8 W2_1.2 K4 L3 M3 (=100, 机动8并入J+C)
门禁: 黑名单(人格泄漏/AI腔/emoji) + exact去重 + MinHash近似去重; K轨JSON数组解析多轮; J轨通用格式探测
输出: data/sft_30m.jsonl data/sft_12m.jsonl + stats/build_v4_report_*.json
"""
import json, os, re, random, argparse, hashlib

G = '/root/autodl-tmp/g2b'
RATIO = {'J': 36, 'B': 8, 'C': 9, 'D': 6, 'E': 4, 'GW': 4, 'A': 8, 'GS': 4, 'H': 4,
         'I': 2, 'W1': 0.8, 'W2': 1.2, 'K': 4, 'L': 3, 'M': 3, 'T': 3}  # v3: T 轨挤自 J/C
SRC = {  # 轨 -> 源文件
    'J': f'{G}/raw/j_track.jsonl',
    'B': f'{G}/cleaned/B.jsonl', 'C': f'{G}/cleaned/C.jsonl', 'D': f'{G}/cleaned/D.jsonl',
    'E': f'{G}/cleaned/E.jsonl', 'GW': f'{G}/cleaned/G.jsonl',
    'A': f'{G}/cleaned_synth/A.jsonl', 'GS': f'{G}/cleaned_synth/G.jsonl',
    'H': f'{G}/cleaned_synth/H.jsonl', 'I': f'{G}/cleaned_synth/I.jsonl',
    'W1': f'{G}/cleaned_synth/W1.jsonl', 'W2': f'{G}/cleaned_synth/W2.jsonl',
    'K': f'{G}/cleaned_synth/K.jsonl', 'L': f'{G}/cleaned_synth/L.jsonl',
    'M': f'{G}/cleaned_synth/M.jsonl', 'T': f'{G}/cleaned_synth/T.jsonl',
}
BLACKLIST = ['系统提示', '人设', '设定为', '作为AI', '我是一个AI', 'AI助手', '语言模型', '被训练',
             '无法回答', '我不能', '对不起，我', 'as an AI', 'I cannot', 'I\'m sorry',
             'system prompt', '训练数据', 'My persona']
EMOJI_RE = re.compile('[\U0001F300-\U0001FAFF\u2600-\u27BF]')
KAOMOJI = ['(｡', '︶', '╥', 'qwq', 'T_T', ':)', ':D', ';)', '＞＜', '(^']
AI_STYLE = ['仿佛在诉说', '不禁', '岁月的长河', '心灵的', '映衬着', '犹如', '恍若', '深深地感受到']


def est_ntok(s):
    return max(1, int(len(s) / 3.2))


def gate_msgs(msgs, track):
    """黑名单门禁: 扫 assistant 内容(K轨只扫铁律词); 返回 None=弃用"""
    hard = ['系统提示', '人设', 'prompt', '被训练', '作为AI', '我是一个AI', 'as an AI',
            'AI助手', '语言模型', '训练数据']
    for m in msgs:
        if m.get('role') != 'assistant':
            continue
        c = m.get('content', '')
        words = hard if track == 'K' else BLACKLIST
        for w in words:
            if w.lower() in c.lower():
                return None
        if EMOJI_RE.search(c) or any(k in c for k in KAOMOJI):
            return None
        if track in ('W1', 'W2', 'K'):
            for a in AI_STYLE:
                if a in c:
                    return None
    return msgs


def lf_fix(msgs):
    """LF sharegpt 硬约束: 偶数+user/assistant 严格交替+system 并入首 user"""
    out = []
    for m in msgs:
        if not isinstance(m, dict):
            return None
        r = m.get('role')
        c = m.get('content', '')
        if not isinstance(c, str):
            c = json.dumps(c, ensure_ascii=False)
        if r == 'tool':
            r, c = 'user', f'<tool_response>\n{c}\n</tool_response>'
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


def norm_text(msgs):
    return re.sub(r'\s+', '', ''.join(m['content'] for m in msgs)).lower()


def j_convert(r):
    """J 轨通用格式探测转换 -> msgs"""
    if isinstance(r, dict):
        if 'messages' in r:
            return r['messages']
        if 'conversations' in r:  # sharegpt {from,value}
            return [{'role': 'user' if x.get('from') in ('human', 'user') else 'assistant',
                     'content': x.get('value', '')} for x in r['conversations']]
        if 'instruction' in r:
            return [{'role': 'user', 'content': r['instruction'] + ('\n\n' + r['input'] if r.get('input') else '')},
                    {'role': 'assistant', 'content': r.get('output', '')}]
    return None


def k_parse(r):
    """K 轨: msgs[0].content = JSON数组字符串 -> 多轮 msgs"""
    raw = (r.get('msgs') or [{}])[0].get('content', '')
    if isinstance(raw, str) and raw.startswith('['):
        try:
            arr = json.loads(raw)
            if isinstance(arr, list) and len(arr) >= 2:
                return [{'role': x.get('role', 'user'), 'content': str(x.get('content', ''))} for x in arr]
        except Exception:
            pass
    return r.get('msgs')


class Dedup:
    """exact + MinHash(6-shingle, 24perm, 8band)"""

    def __init__(self):
        self.exact = set()
        self.users = set()  # 同题多解: user 键去重(舍九取一)
        self.tables = [dict() for _ in range(8)]
        A = [random.Random(i + 1).getrandbits(61) | 1 for i in range(24)]
        B = [random.Random(i + 100).getrandbits(61) for i in range(24)]
        self.A, self.B = A, B
        self._next = 2 ** 61 - 1

    def _sig(self, t):
        t = t[:3000]
        sh = {hash(t[i:i + 6]) for i in range(0, max(len(t) - 6, 1), 1)}
        sig = []
        for a, b in zip(self.A, self.B):
            sig.append(min((a * h + b) % self._next for h in sh))
        return sig

    def check(self, msgs):
        t = norm_text(msgs)
        if not t or len(t) < 20:
            return False
        ut = norm_text([m for m in msgs if m['role'] == 'user'])
        if ut in self.users:
            return False  # 同 user 只留一条
        h = hashlib.md5(t.encode()).hexdigest()
        if h in self.exact:
            return False
        sig = self._sig(t)
        for band in range(8):
            key = tuple(sig[band * 3:(band + 1) * 3])
            if key in self.tables[band]:
                return False  # 近似重复
            self.tables[band][key] = 1
        self.exact.add(h)
        self.users.add(ut)
        return True


POOL = {}


def chunk_msgs(msgs, max_tok=3000, per_rec=4):
    """长多轮对话分窗: 每窗 <=max_tok tokens, 保留 system 前缀, 每样本最多 per_rec 窗"""
    sys_m = [m for m in msgs if m.get('role') == 'system']
    body = [m for m in msgs if m.get('role') != 'system']
    chunks, cur, cur_t = [], [], 0
    for m in body:
        t = est_ntok(m.get('content') or '')
        if cur and cur_t + t > max_tok:
            chunks.append(cur)
            cur, cur_t = [], 0
        cur.append(m)
        cur_t += t
    if cur:
        chunks.append(cur)
    chunks = [c for c in chunks if sum(est_ntok(x.get('content') or '') for x in c) >= 120]
    if len(chunks) > per_rec:
        step = len(chunks) / per_rec
        chunks = [chunks[int(i * step)] for i in range(per_rec)]
    return [(sys_m + c) for c in chunks]


def load_track(tr, dedup, limit=4000, rng=None):
    p = SRC[tr]
    if not os.path.exists(p):
        return []
    rng = rng or random
    lines, n = [], 0
    with open(p, encoding='utf-8') as f:          # 流式蓄水池: O(limit) 内存
        for line in f:
            if n < limit:
                lines.append(line)
            else:
                j = rng.randrange(n + 1)
                if j < limit:
                    lines[j] = line
            n += 1
    out = []
    for line in lines:
        try:
            r = json.loads(line)
        except Exception:
            continue
        if tr == 'J':
            m = j_convert(r)
        elif tr == 'K':
            m = k_parse(r)
        else:
            m = r.get('msgs')
        if not m:
            continue
        tot = sum(est_ntok(x.get('content') or '') for x in m)
        variants = chunk_msgs(m) if tot > 8000 else [m]
        for m in variants:
            mm = lf_fix(m)
            if not mm:
                continue
            mm = gate_msgs(mm, tr)
            if not mm:
                continue
            if not dedup.check(mm):
                continue
            ntok = sum(est_ntok(x['content']) + 8 for x in mm)
            if ntok > 8000:  # 仍过长则弃用
                continue
            out.append({'msgs': mm, 'ntok': ntok, 'track': tr})
    return out


def mix(ratio, budget, seed, tag):
    rng = random.Random(seed)
    dedup = Dedup()
    out = open(f'{G}/data/{tag}.jsonl', 'w', encoding='utf-8')
    report = {}
    total_tok = 0
    for tr, pct in ratio.items():
        cap = budget * pct / 100
        if tr not in POOL:                       # 每轨只装载一次, 两个 mix 复用
            lim = min(4000, max(600, int(cap / 1000) * 5))
            POOL[tr] = load_track(tr, dedup, limit=lim, rng=rng)
            rng.shuffle(POOL[tr])
        cands = POOL[tr]
        got, tok = [], 0
        for r in cands:
            if tok + r['ntok'] > cap and got:
                continue
            got.append(r)
            tok += r['ntok']
            if tok >= cap:
                break
        for r in got:
            out.write(json.dumps(r, ensure_ascii=False) + '\n')
        report[tr] = {'n': len(got), 'tok': tok, 'cap': int(cap), 'cand': len(cands)}
        total_tok += tok
        print(tag, tr, report[tr], flush=True)
    out.close()
    print(tag, 'TOTAL', total_tok, flush=True)
    json.dump(report, open(f'{G}/stats/build_v4_report_{tag}.json', 'w'), indent=1)
    return total_tok


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget', type=float, default=30_000_000)
    ap.add_argument('--budget-tiny', type=float, default=12_000_000)
    a = ap.parse_args()
    os.makedirs(f'{G}/data', exist_ok=True)
    os.makedirs(f'{G}/stats', exist_ok=True)
    t1 = mix(RATIO, a.budget, 42, 'sft_30m')
    t2 = mix(RATIO, a.budget_tiny, 43, 'sft_12m')
    json.dump({'sft_30m': t1, 'sft_12m': t2}, open(f'{G}/stats/build_v4_totals.json', 'w'), indent=1)
