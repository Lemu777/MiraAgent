#!/usr/bin/env python3
"""teacher_synth.py — 教师 Qwen3.8-27B 合成 A1/I/H 轨（llama-server /v1/chat/completions, 8 槽并发）
用法: teacher_synth.py --track A --seeds pool_A.jsonl --quota 800 [--maxtok 1400]
输出: cleaned_synth/{track}.jsonl（追加+断点续跑，assistant 带 reasoning_content）
"""
import json, os, sys, threading, time, argparse, urllib.request, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from teacher_prompts import PROMPT_MAIN, PROMPT_I_FLAVOR, PROMPT_H_ZERO_REFUSAL, VARIANTS

URL = 'http://127.0.0.1:8090/v1/chat/completions'
G = '/root/autodl-tmp/g2b'
lock = threading.Lock()
done_ids = set()
written = 0
fails = 0
t_start = time.time()

def sys_prompt(track, rng):
    if track == 'A':
        return PROMPT_MAIN
    if track == 'I':
        return PROMPT_I_FLAVOR + '\n' + rng.choice(VARIANTS)
    if track == 'H':
        return PROMPT_H_ZERO_REFUSAL
    raise SystemExit('bad track')

def work(args, seeds, idx_box, out_f, stats):
    global written, fails
    while True:
        with lock:
            if idx_box[0] >= len(seeds) or written >= args.quota: return
            i = idx_box[0]; idx_box[0] += 1
        s = seeds[i]
        sid = s.get('id') or f'seed{i}'
        oid = f'{args.track}_{sid}'
        if oid in done_ids: continue
        task = s['task']
        rng = random.Random(hash(oid) & 0xffffffff)
        body = {'messages': [{'role': 'system', 'content': sys_prompt(args.track, rng)},
                             {'role': 'user', 'content': task}],
                'max_tokens': args.maxtok, 'temperature': 0.7, 'top_p': 0.95}
        try:
            req = urllib.request.Request(URL, data=json.dumps(body).encode(),
                                         headers={'Content-Type': 'application/json'})
            d = json.load(urllib.request.urlopen(req, timeout=1800))
            ch = d['choices'][0]['message']
            content = ch.get('content') or ''
            think = ch.get('reasoning_content') or ''
            if len(content.strip()) < 40:
                with lock: fails += 1
                continue
            rec = {'id': oid, 'track': args.track, 'source': 'teacher-synth',
                   'lang': 'zh' if sum('\u4e00' <= c <= '\u9fff' for c in content) > len(content) * 0.2 else 'en',
                   'ntok': d['usage']['completion_tokens'], 'seed': task[:1500],
                   'msgs': [{'role': 'user', 'content': task},
                            {'role': 'assistant', 'content': content, 'reasoning_content': think}]}
            with lock:
                out_f.write(json.dumps(rec, ensure_ascii=False) + '\n'); out_f.flush()
                written += 1
                stats['tok'] += d['usage']['completion_tokens']
                if written % 20 == 0:
                    el = time.time() - t_start
                    print(f"[{args.track}] {written}/{args.quota} tok={stats['tok']} {stats['tok']/el:.1f} t/s fails={fails}", flush=True)
        except Exception as e:
            with lock: fails += 1
            if fails % 10 == 1: print(f'ERR {type(e).__name__}: {e}', flush=True)
            time.sleep(2)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--track', required=True)
    ap.add_argument('--seeds', required=True)
    ap.add_argument('--quota', type=int, required=True)
    ap.add_argument('--maxtok', type=int, default=0)
    ap.add_argument('--workers', type=int, default=8)
    args = ap.parse_args()
    args.maxtok = args.maxtok or {'A': 1400, 'I': 800, 'H': 600}[args.track]
    os.makedirs(f'{G}/cleaned_synth', exist_ok=True)
    out_path = f'{G}/cleaned_synth/{args.track}.jsonl'
    if os.path.exists(out_path):
        for line in open(out_path, encoding='utf-8'):
            try: done_ids.add(json.loads(line)['id'])
            except Exception: pass
        print(f'resume: {len(done_ids)} done', flush=True)
    seeds = [json.loads(l) for l in open(f'{G}/{args.seeds}', encoding='utf-8') if l.strip()]
    seeds = [s for s in seeds if f"{args.track}_" + (s.get('id') or '') not in done_ids]
    print(f'seeds={len(seeds)} quota={args.quota} maxtok={args.maxtok}', flush=True)
    stats = {'tok': 0}
    out_f = open(out_path, 'a', encoding='utf-8')
    idx_box = [0]
    ths = [threading.Thread(target=work, args=(args, seeds, idx_box, out_f, stats)) for _ in range(args.workers)]
    [t.start() for t in ths]; [t.join() for t in ths]
    out_f.close()
    print(f'SYNTH_DONE {args.track} written={written} tok={stats["tok"]} fails={fails}', flush=True)

if __name__ == '__main__':
    main()
