#!/usr/bin/env python3
"""g2b 多轨清洗：raw 各轨 -> 统一 {id,track,source,lang,msgs} JSONL。
内存安全（cgroup 2GB）：逐文件流式；去重=全局 md5 + 归一化 md5 双级（跨轨）。
MinHash 留给 GPU 阶段合成轨在线查重（此处仅精确+归一化两级）。
用法: python3 clean_g2b.py --probe   # 每轨打印首行 schema
      python3 clean_g2b.py           # 全量清洗
      python3 clean_g2b.py --tracks B,C
"""
import json, os, re, sys, gzip, hashlib, argparse
from collections import Counter

RAW = 'raw'; OUT = 'cleaned'; STATS = 'stats'

TRACK_MAP = {
    'publicai-dev_Trajector-SWE-20K__': 'B',
    'SWE-bench_SWE-smith__': 'B',
    'SWE-bench_SWE-smith-trajectories__': 'B2',
    'nvidia_SWE-Zero-openhands-trajectories__': 'B',
    'nv-community_SWE-Zero-openhands-trajectories__': 'B',
    'togethercomputer_CoderForge-Preview__': 'C',
    'nvidia_Nemotron-Post-Training-Dataset-v2__': 'D',
    'nv-community_Nemotron-Post-Training-Dataset-v2__': 'D',
    'open-thoughts_OpenThoughts3-1.2M__': 'E',
    'starvector_SVG-Stack__': 'F',
    'Salesforce_xlam-function-calling-60k__': 'G',
    'mlabonne_ToolACE__': 'G',
    'Team-ACE_ToolACE__': 'G',
    'mlabonne_ToolACE__': 'G',
}

URL_RE = re.compile(r'https?://\S+')

def norm(t):
    t = t.replace('\r\n', '\n').replace('\r', '\n')
    t = re.sub(r'\n{4,}', '\n\n\n', t)
    t = re.sub(r'[ \t]{3,}', '  ', t)
    t = ''.join(ch for ch in t if ch >= ' ' or ch in '\n\t')
    return t.strip()

def flat(content):
    """content: str | list[{type,text}] -> str"""
    if isinstance(content, str): return content
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, dict):
                parts.append(b.get('text') or b.get('content') or '')
            else:
                parts.append(str(b))
        return '\n'.join(parts)
    if content is None: return ''
    return json.dumps(content, ensure_ascii=False)

def _norm_msgs(v):
    """统一 role/from + content/value 两种方言"""
    out = []
    for m in v:
        if not isinstance(m, dict): continue
        r = m.get('role') or m.get('from')
        if r in ('human', 'user'): r = 'user'
        elif r in ('gpt', 'assistant', 'model'): r = 'assistant'
        if r not in ('user', 'assistant', 'system', 'tool'): continue
        c = m.get('content', m.get('value'))
        if c is None: continue
        if not isinstance(c, str): c = flat(c)
        if not c.strip(): continue
        out.append({'role': r, 'content': c})
    return out if len(out) >= 2 else None

def find_msgs(obj):
    """宽松找 messages 轨迹字段（B/D/E/SWE 各家 schema 不一；兼容 JSON 字符串）"""
    if isinstance(obj, str):
        s = obj.lstrip()
        if s[:1] == '[':
            try:
                r = json.loads(obj)
                if isinstance(r, list) and r and isinstance(r[0], dict) and ('role' in r[0] or 'from' in r[0]):
                    return _norm_msgs(r)
                return find_msgs(r)
            except Exception:
                return None
        return None
    if isinstance(obj, dict):
        for k in ('messages', 'conversation', 'conversations', 'trajectory', 'turns'):
            v = obj.get(k)
            if isinstance(v, list) and v and isinstance(v[0], dict) and ('role' in v[0] or 'from' in v[0]):
                r = _norm_msgs(v)
                if r: return r
        for v in obj.values():
            if isinstance(v, (dict, list, str)):
                r = find_msgs(v)
                if r: return r
    elif isinstance(obj, list):
        for v in obj[:3]:
            r = find_msgs(v)
            if r: return r
    return None

def msgs_from_simple(obj):
    """xlam {query,answers,tools} -> OpenAI 风格"""
    q = obj.get('query') or obj.get('question') or ''
    a = obj.get('answers')
    if not isinstance(a, (list, dict)):
        a = obj.get('answer') or ''
    msgs = [{'role': 'user', 'content': str(q)}]
    msgs.append({'role': 'assistant', 'content': json.dumps(a, ensure_ascii=False) if not isinstance(a, str) else a})
    return msgs

def parse_B(row):
    m = find_msgs(row)
    if m: return {'msgs': m}
    ps = row.get('problem_statement'); patch = row.get('patch')
    if isinstance(ps, str) and isinstance(patch, str) and len(ps) > 80 and patch.strip():
        return {'msgs': [{'role': 'user', 'content': f"修复以下问题，给出补丁：\n\n{ps}"},
                         {'role': 'assistant', 'content': f"```diff\n{patch}\n```"}]}
    return None

IM_RE = re.compile(r'<\|im_start\|>(system|user|assistant|tool)\n(.*?)<\|im_end\|>', re.S)

def parse_C(row):  # CoderForge tokenized parquet: 从 chat_template_applied 还原 messages, reward 过滤
    try:
        if float(row.get('reward') or 0) < 0.5: return None
    except Exception: pass
    txt = row.get('chat_template_applied') or ''
    if not txt: return None
    msgs = [{'role': r, 'content': c.strip()} for r, c in IM_RE.findall(txt)]
    if len(msgs) < 2: return None
    return {'msgs': msgs}

def parse_D(row):
    m = find_msgs(row)
    return {'msgs': m} if m else None

def parse_E(row):
    m = find_msgs(row)
    if m: return {'msgs': m, 'source_field': row.get('source')}
    p = row.get('problem') or row.get('question')
    if p:
        sol = row.get('solutions') or []
        if sol and isinstance(sol[0], dict) and sol[0].get('messages'):
            return {'msgs': [{'role': 'user', 'content': str(p)}] + sol[0]['messages'], 'source_field': row.get('source')}
    return None

def parse_F(row):
    svg = None; prompt = None
    for k, v in row.items():
        if isinstance(v, str) and '<svg' in v[:200]: svg = v
        if isinstance(v, str) and k in ('caption', 'prompt', 'description', 'text', 'prompts'): prompt = v
    if isinstance(prompt, list): prompt = prompt[0] if prompt else None
    if not svg or not prompt: return None
    return {'msgs': [{'role': 'user', 'content': str(prompt)}, {'role': 'assistant', 'content': svg}]}

def parse_G(row):
    m = find_msgs(row)
    if m: return {'msgs': m, 'tools': row.get('tools')}
    if row.get('query'): return {'msgs': msgs_from_simple(row), 'tools': row.get('tools')}
    return None

PARSE = {'B': parse_B, 'B2': parse_B, 'C': parse_C, 'D': parse_D, 'E': parse_E, 'G': parse_G}  # F(SVG-Stack) 无 caption → 不构成指令对，跳过

def lang_of(text):
    zh = len(re.findall(r'[\u4e00-\u9fff]', text)); en = len(re.findall(r'[A-Za-z]', text))
    tot = max(zh + en, 1)
    return 'zh' if zh / tot > 0.3 and zh > en else ('en' if en / tot > 0.3 else 'mix')

def est_ntok(s): return max(1, int(len(s) / 3.2))

def probe(dry_files):
    import pyarrow.parquet as pq
    seen = set()
    for path in dry_files:
        tr = TRACK_MAP.get(os.path.basename(os.path.dirname(path)) + '__'.join(['']) , None)
        tr = TRACK_MAP.get(os.path.basename(os.path.dirname(path)) if os.path.basename(os.path.dirname(path)).endswith('__') else '', '')
        if tr in seen: continue
        seen.add(tr)
        print(f'== track {tr} {path}')
        if path.endswith('.parquet'):
            t = pq.read_table(path, columns=None)
            print('  parquet cols:', t.schema.names[:20])
            row = t.slice(0, 1).to_pylist()[0]
        else:
            op = gzip.open if path.endswith('.gz') else open
            with op(path, 'rt', encoding='utf-8', errors='ignore') as f:
                first = f.readline()
                if first.lstrip()[:1] == '[':
                    arr = json.loads(first + f.read())
                    row = arr[0] if isinstance(arr, list) and arr else arr
                else:
                    row = json.loads(first)
        for k, v in list(row.items())[:15]:
            s = json.dumps(v, ensure_ascii=False)[:120] if not isinstance(v, str) else v[:120]
            print(f'  {k}: {type(v).__name__} = {s}')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--probe', action='store_true')
    ap.add_argument('--tracks', default='')
    args = ap.parse_args()
    only = set(args.tracks.split(',')) if args.tracks else None

    files = {}
    for d in os.listdir(RAW):
        tr = TRACK_MAP.get(d)
        if tr: files.setdefault(tr, []).extend(os.path.join(RAW, d, f) for f in sorted(os.listdir(os.path.join(RAW, d))))
    if args.probe:
        probe([fs[0] for fs in files.values() if fs]); return

    os.makedirs(OUT, exist_ok=True); os.makedirs(STATS, exist_ok=True)
    global md5_all, nmd5_all
    md5_all, nmd5_all = set(), set()
    for tr, fs in sorted(files.items()):
        if only and tr not in only: continue
        if tr not in PARSE:
            print(f'skip track {tr}: no parser'); continue
        stats = Counter(); out = open(f'{OUT}/{tr}.jsonl', 'w', encoding='utf-8')
        for path in fs:
            if path.endswith('.parquet'):
                try:
                    import pyarrow.parquet as pq
                    pf = pq.ParquetFile(path)
                    for batch in pf.iter_batches(batch_size=512):
                        for row in batch.to_pylist(): stats.update(emit(PARSE[tr], row, tr, path, out, stats))
                except Exception as e:
                    stats['parquet_err'] += 1; print(f'parquet {path}: {e}', file=sys.stderr)
            elif path.endswith(('.jsonl', '.json')):
                op = gzip.open if path.endswith('.gz') else open
                with op(path, 'rb') as f:
                    is_arr = f.read(64).lstrip()[:1] == b'['
                if is_arr:
                    with op(path, 'rt', encoding='utf-8', errors='ignore') as f:
                        rows = json.load(f)
                    if isinstance(rows, dict): rows = [rows]
                    for row in rows:
                        stats['total'] += 1
                        emit(PARSE[tr], row, tr, path, out, stats)
                else:
                    with op(path, 'rt', encoding='utf-8', errors='ignore') as f:
                        for line in f:
                            stats['total'] += 1
                            try: row = json.loads(line)
                            except Exception: stats['bad_json'] += 1; continue
                            emit(PARSE[tr], row, tr, path, out, stats)
            else:
                stats['skip_ext'] += 1
        out.close()
        with open(f'{STATS}/clean_{tr}.json', 'w') as f:
            json.dump(dict(stats), f, indent=1)
        print(tr, dict(stats))

def emit(parse, row, tr, path, out, stats):
    stats['total'] += 1
    r = parse(row)
    if not r: stats['parse_fail'] += 1; return {}
    msgs = r['msgs']
    for m in msgs:
        if not isinstance(m.get('content'), str): m['content'] = flat(m.get('content'))
        m.pop('reasoning_content', None) if not m.get('reasoning_content') else None
    full = '\n'.join(m.get('content', '') for m in msgs)
    if len(full) < 80: stats['too_short'] += 1; return {}
    normed = norm(full)
    key = hashlib.md5(normed.encode()).hexdigest()
    nk = hashlib.md5(re.sub(r'\s+', '', normed.lower()).encode()).hexdigest()
    if key in md5_all: stats['dup_md5'] += 1; return {}
    if nk in nmd5_all: stats['dup_norm'] += 1; return {}
    md5_all.add(key); nmd5_all.add(nk)
    rec = {'id': key[:16], 'track': tr, 'source': os.path.basename(os.path.dirname(path)).rstrip('_'),
           'lang': lang_of(full), 'ntok': est_ntok(normed), 'msgs': msgs}
    if r.get('tools'): rec['tools'] = r['tools']
    if r.get('source_field'): rec['src2'] = r['source_field']
    out.write(json.dumps(rec, ensure_ascii=False) + '\n')
    stats['kept'] += 1
    return {}

if __name__ == '__main__':
    main()
