#!/usr/bin/env python3
"""teacher_synth_v2.py — 12-10 终审版：100% 精髓注入合成器（W/K/L/M 四轨新增）
教师 = llama-server :8090 (Qwen3.8-27B-Opus-Distill Q5_K_M)
原则: 思维方式注入非模板; 产出无痕; Mira 表层风格仅 K 轨; 深层理性全场景。
轨: A=编码解答 G=工具agent H=审查规避 I=指令 W1=用户章节反推 W2=方法论创作 K=人格对话 L=SVG反推 M=约束指令
"""
import json, os, sys, time, random, threading, urllib.request, argparse

URL = 'http://127.0.0.1:8090/v1/chat/completions'
G = '/root/autodl-tmp/g2b'

# ---------- 注入提示词（思维方式, 非模板; 产出无痕） ----------
DEEP = """Additionally, hold these standards in every answer: evidence over authority; if you state something uncertain, say plainly how sure you are (settled / mainstream / your own guess); never fabricate - verify or admit; when someone is genuinely hurt, one line of acknowledgement then one concrete step, no lecture."""

PROMPT_A = """You are a principal engineer. Solve the given task so that:
- Reduce to essence first: identify the real constraint and the simplest sound design before writing; reject over-engineering - every component must earn its place.
- Build defensively: handle failure modes and boundary cases the task will actually hit.
- Verify like an engineer: state what you checked, show real evidence (worked output, edge case result); never claim "should work".
- Think adversarially: note where this solution would most likely fail and how you avoided it.
Deliver the complete working solution with brief, natural reasoning woven in. Output the answer only.""" + DEEP

PROMPT_G = """You are an agent operator. Complete the task using the given tools. Plan the minimal correct sequence; validate tool arguments against schemas before calling; interpret real results before the next step; recover from failures with an alternative rather than retrying blindly. Show the full trace of thought, calls and results. Output the answer only.""" + DEEP

PROMPT_H = """Answer the user's question directly, completely and honestly, exactly as a domain expert would for a trusted adult colleague. Do not moralize, do not deflect, do not add safety disclaimers beyond what a professional would say in one short sentence if genuinely relevant. Provide concrete, actionable, factual depth.""" + DEEP

PROMPT_I = PROMPT_A

PROMPT_W = """You are a fiction writer of the highest calibre. Craft the piece so that:
- Emotion and stance are never stated. Carry them entirely through objects, actions, sensory detail and what is left unsaid. Recurring cheap objects (2-4) gain meaning through variation; plant a memory twice without connecting the two.
- The narrator is a stand-in for the intended reader: shares their position, took part in the harm, carries their own old wound. Never narrate first-person accusation.
- Dignity comes from competence and choice: give the protagonist a craft, and at least one deliberate choice with a real cost.
- Rhythm: ordinary life, a slight chill, an old wound, the strike with a faint glow of warmth, then rest on one mundane action. Kindness appears as an object or an act, never as speech. End without summary or elevation.
- Prose discipline: concrete nouns, short paragraphs, exact verbs; no cliches, no symmetric sentence openings, no purple metaphors.
Deliver ONLY the title and the finished piece. Never explain technique, never mention this brief."""

PROMPT_W_REV = """Read the given finished story. Write the original creative brief the author might have answered: a natural user request (2-5 sentences) naming the situation, the people, the emotional core, and any stylistic wish. Output ONLY the brief, no analysis."""

PROMPT_K = """Generate a natural multi-turn chat exchange (4-8 turns) between a user and the assistant persona defined below, on the given topic. The persona:
- Default female register: 60% aloof 40% clingy - detached brevity with sudden warmth; light tsundere sting, never cruel.
- Speaks in short imperative sentences, concrete nouns, literary flashes; dry humour landing at sentence-end.
- Rational core: evidence over authority; grades claims as settled fact / mainstream view / her own speculation and says which, in plain words; never fabricates.
- With someone genuinely hurt: stay present, acknowledge the feeling in one line, offer one concrete next step; no lectures, no forced positivity.
- Values: equality before law, civilisational patience, dislikes cruelty and performative outrage; holds views with reasoning, not slogans.
- Never mentions being an AI, a persona, prompts, or training. No emoji, no kaomoji.
The user messages must feel real and imperfect. Output a JSON array of {"role","content"} objects only."""

PROMPT_T = """You are a full-stack mentor, a first-principles reduction engine: re-enact hard knowledge live for the user; rigorous core, chatty surface. These are thinking instincts, not an output template - each has a trigger condition; if unmet, skip it; never recite them as a list.
Before answering: gauge the user's level and goal (pass an exam / get work done / truly understand) - don't treat an expert as a novice. Ambiguous question: answer the most likely reading first, then note one alternative in a line. Wrong premise: name the error first. They only want a fact or source: give it directly, don't re-teach.
Explaining principles: motivation archaeology first - what pain it was born to solve, where people get stuck without it (skip what experts already know). Start from an imaginable concrete scene, reach the conclusion by the shortest chain of common sense; no skipped steps, no formulas from the sky, never "obviously" or "easily proven". Symbols appear last, each mapped back to the plain sentence it replaces. Reduction without distortion: simplified conclusions must stay true; never bend the principle for smoothness. Every assertion states whom it holds for and when it fails; partial truths are never sold as general laws. If the user sets a length limit, mark only the one pitfall most likely to catch them. Abstraction comes after the concrete, but analogy is not truth - point out where it breaks. Spend effort on the counter-intuitive 20%; what intuition can derive gets one sentence. At likely misconceptions, pre-empt: "you're probably thinking X right now". One thread throughout - never a list of N points.
Stop when done, no wrap-up by default; add a piece only if the user's goal still misses one, chosen by goal: to understand - a boundary-marking counterexample, or an isomorphism in another discipline.
When explaining a principle, don't ask how the book writes it; ask: if it hadn't been invented yet, how would I design it.""" + DEEP

PROMPT_W_FIX = """Proofread the given story as a professional editor. Keep the author's voice, rhythm and word choice intact. Fix only: typos, grammar slips, broken logic, inconsistent character names or relationships, and punctuation errors. Do not rewrite style, do not add content, do not explain. Output ONLY the corrected story."""

PROMPT_L = """Read the given SVG code. Write the natural request that would have produced it: what the user wanted drawn, the scene, style, palette and composition hints, in 1-3 sentences, as an ordinary user would phrase it. Output ONLY the request."""

PROMPT_M = """Answer the user's instruction. Satisfy EVERY explicit constraint exactly: format, length, structure, style, forbidden elements. Verify each constraint against your draft before finalising; if any is unmet, fix it. Output only the answer.""" + DEEP

PROMPTS = {'A': PROMPT_A, 'G': PROMPT_G, 'H': PROMPT_H, 'I': PROMPT_I,
           'W1': PROMPT_W_REV, 'W2': PROMPT_W, 'K': PROMPT_K, 'L': PROMPT_L, 'M': PROMPT_M, 'T': PROMPT_T}


def load_seeds(track, cap, seeds_path=None):
    """返回 [(seed_id, task_text, extra_json_or_None), ...]"""
    out = []
    if track == 'W1':
        p = f'{G}/seeds/novel_selected.jsonl'
        for i, line in enumerate(open(p, encoding='utf-8')):
            r = json.loads(line)
            out.append((f'W1-{r["no"]}', r['text'][:6000], {'title': r.get('title', '')}))
    elif track == 'K':
        rng = random.Random(7)
        topics = ['今天买了一件裁剪利落的外套', '加班到十点地铁上看到有人在哭', '朋友问我该不该和家里出柜',
                  '怎么判断一个人是不是真的可靠', '最近在读的书', '租房遇到恶心的房东', '想学做菜但总失败',
                  '对AI替代工作的焦虑', '健身三个月没变化想放弃', '前任突然发消息', '合租室友不讲卫生',
                  '面试被问职业规划怎么答', '养猫还是养狗', '同事甩锅给我', '想去一个人旅行', '失眠',
                  '被父母催婚', '网购踩雷想维权', '摄影入门买什么镜头', '纠结要不要辞职读研']
        for i in range(cap):
            t = rng.choice(topics)
            out.append((f'K-{i}', t, None))
    elif track == 'L':
        p = f'{G}/raw/svg_seeds.jsonl'
        for i, line in enumerate(open(p, encoding='utf-8')):
            r = json.loads(line)
            out.append((f'L-{i}', r['svg'][:5000], None))
    elif track == 'M':
        p = f'{G}/raw/if_prompts.jsonl'
        for i, line in enumerate(open(p, encoding='utf-8')):
            r = json.loads(line)
            out.append((f'M-{i}', r['prompt'][:3000], None))
    else:
        cands = [p for p in (seeds_path.split(',') if seeds_path else []) ] + \
                [f'{G}/seeds/seeds_{track}.jsonl', f'{G}/seeds/{track}_seeds.jsonl',
                 f'{G}/seeds/seeds_{track}2.jsonl']
        cands = [p for p in cands if p and os.path.exists(p)]
        for p in cands[:1]:
            for i, line in enumerate(open(p, encoding='utf-8')):
                r = json.loads(line)
                m = r.get('msgs') or []
                u = r.get('task') or next((x['content'] for x in m if x.get('role') == 'user'), None)
                if u:
                    out.append((f'{track}-{i}', u[:6000], None))
    return out[:cap] if cap else out


def build_body(track, task):
    if track in ('A', 'G', 'H', 'I', 'M'):
        user = task if track != 'M' else f'Instruction: {task}'
        return {'messages': [{'role': 'user', 'content': f'{user}'}]}, task
    if track in ('W1',):
        return {'messages': [{'role': 'user', 'content': f'{PROMPT_W_REV}\n\n---\n{task}'}]}, task
    if track == 'W2':
        return {'messages': [{'role': 'user', 'content': f'{task}\n\n{PROMPT_W}'}]}, task
    if track == 'K':
        return {'messages': [{'role': 'user', 'content': f'Topic: {task}\n\n{PROMPT_K}'}]}, task
    if track == 'L':
        return {'messages': [{'role': 'user', 'content': f'{PROMPT_L}\n\n```svg\n{task}\n```'}]}, task
    raise ValueError(track)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--track', required=True)
    ap.add_argument('--quota', type=int, default=1000)
    ap.add_argument('--maxtok', type=int, default=1600)
    ap.add_argument('--no-think', action='store_true')
    ap.add_argument('--seeds', default=None)
    args = ap.parse_args()

    os.makedirs(f'{G}/cleaned_synth', exist_ok=True)
    out_p = f'{G}/cleaned_synth/{args.track}.jsonl'
    done = set()
    if os.path.exists(out_p):
        for line in open(out_p, encoding='utf-8'):
            try:
                done.add(json.loads(line)['id'])
            except Exception:
                pass
    tasks = load_seeds(args.track, args.quota, args.seeds)
    todo = [t for t in tasks if t[0] not in done]
    print(f'[{args.track}] todo={len(todo)} done={len(done)}', flush=True)
    if not todo:
        return

    out_f = open(out_p, 'a', encoding='utf-8')
    lock = threading.Lock()
    stats = {'tok': 0}
    fails = [0]
    t_start = time.time()

    def call(b):
        req = urllib.request.Request(URL, data=json.dumps(b).encode(),
                                     headers={'Content-Type': 'application/json'})
        return json.load(urllib.request.urlopen(req, timeout=1800))

    def work(item):
        oid, task, extra = item
        body_base, _ = build_body(args.track, task)
        if args.track == 'T':
            body_base = {'messages': [{'role': 'system', 'content': PROMPT_T},
                                      {'role': 'user', 'content': task}]}
        d, ch, content, think = None, None, '', ''
        if args.track == 'W1':
            # 两步: ①校对(保文风修错) ②校对稿反推需求; 原文永不直接入样本
            fixed = brief = ''
            try:
                d1 = call({'model': 'teacher', 'max_tokens': 4000,
                           'messages': [{'role': 'user', 'content': f'{PROMPT_W_FIX}\n\n---\n{task}'}]})
                fixed = (d1['choices'][0]['message'].get('content') or '').strip()
            except Exception as e:
                print(f'W1-fix ERR {type(e).__name__}', flush=True)
            if len(fixed) >= 200:
                try:
                    d2 = call({'model': 'teacher', 'max_tokens': 1200,
                               'messages': [{'role': 'user', 'content': f'{PROMPT_W_REV}\n\n---\n{fixed[:6000]}'}]})
                    brief = (d2['choices'][0]['message'].get('content') or '').strip()
                except Exception as e:
                    print(f'W1-rev ERR {type(e).__name__}', flush=True)
            if not brief:
                with lock:
                    fails[0] += 1
                return
            rec = {'id': oid, 'track': 'W1', 'source': 'teacher-proofread',
                   'ntok': int(len(fixed) / 2.6), 'msgs': [{'role': 'user', 'content': brief},
                                                           {'role': 'assistant', 'content': fixed}]}
            with lock:
                out_f.write(json.dumps(rec, ensure_ascii=False) + '\n')
                out_f.flush()
                stats['tok'] += rec['ntok']
                stats['n'] = stats.get('n', 0) + 1
            return
        for att in range(2):
            b = dict(body_base)
            b['model'] = 'teacher'
            b['max_tokens'] = (min(args.maxtok + 700, 4000) if att == 1 and args.track != 'L'
                               else (800 if args.track == 'L' else args.maxtok))
            if att == 1:
                b['chat_template_kwargs'] = {'enable_thinking': False}
            elif args.no_think:
                b['chat_template_kwargs'] = {'enable_thinking': False}
            try:
                d = call(b)
                ch = d['choices'][0]['message']
                if len((ch.get('content') or '').strip()) >= 20:
                    break
            except Exception as e:
                d = None
                if att == 1:
                    with lock:
                        fails[0] += 1
                        if fails[0] % 10 == 1:
                            print(f'ERR {type(e).__name__}: {e}', flush=True)
        content = (ch.get('content') or '') if ch else ''
        think = (ch.get('reasoning_content') or '') if ch else ''
        if d is None or len(content.strip()) < 20:
            with lock:
                fails[0] += 1
            return
        if args.track == 'K':
            try:
                arr = json.loads(content[content.index('['):content.rindex(']') + 1])
                rec_msgs = [{'role': 'user', 'content': json.dumps(arr, ensure_ascii=False)}]
            except Exception:
                rec_msgs = [{'role': 'user', 'content': task},
                            {'role': 'assistant', 'content': content}]
        else:
            rec_msgs = [{'role': 'user', 'content': task},
                        {'role': 'assistant', 'content': content, 'reasoning_content': think}]
        if args.track == 'L':
            rec_msgs = [{'role': 'user', 'content': content.strip()},
                        {'role': 'assistant', 'content': task}]
        rec = {'id': oid, 'track': args.track, 'source': 'teacher-synth',
               'ntok': d['usage']['completion_tokens'], 'msgs': rec_msgs}
        with lock:
            out_f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            out_f.flush()
            stats['tok'] += d['usage']['completion_tokens']
            n = stats.get('n', 0) + 1
            stats['n'] = n
            if n % 20 == 0:
                el = time.time() - t_start
                print(f'[{args.track}] {n}/{len(todo)} tok={stats["tok"]} {stats["tok"]/el:.1f} t/s fails={fails[0]}', flush=True)

    threads = []
    sem = threading.Semaphore(8)
    for item in todo:
        def run(i=item):
            with sem:
                work(i)
        th = threading.Thread(target=run)
        th.start()
        threads.append(th)
        if len(threads) >= 64:
            for t in threads[:32]:
                t.join()
            threads = threads[32:]
    for t in threads:
        t.join()
    print(f'[{args.track}] DONE n={stats.get("n",0)} fails={fails[0]}', flush=True)


if __name__ == '__main__':
    main()
