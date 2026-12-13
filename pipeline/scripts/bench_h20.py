#!/usr/bin/env python3
"""bench_h20.py — 单模型 benchmark: chat×6 + agent×4, 全过程 JSON 留痕
用法: bench_h20.py --gguf <path> --name <model> --tag <q4km|q5km>
产出: /root/autodl-tmp/g2b/bench/<name>-<tag>.json
"""
import argparse, json, os, signal, subprocess, sys, time, urllib.request

G = '/root/autodl-tmp/g2b'
LLC = f'{G}/llama.cpp'
PY = '/root/miniconda3/bin/python'
PORT = 8123
BASE = f'http://127.0.0.1:{PORT}/v1'

def req(path, payload=None, timeout=300):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(BASE + path, data=data, headers={'Content-Type': 'application/json'})
    t0 = time.time()
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        body = json.loads(resp.read())
    return body, time.time() - t0

def chat(messages, tools=None, maxtok=512, temp=0.3):
    p = {'model': 'bench', 'messages': messages, 'max_tokens': maxtok, 'temperature': temp}
    if tools: p['tools'] = tools
    return req('/chat/completions', p)

CHAT_SUITE = [
    ('zh_chat', '你好呀，今天工作特别累，陪我聊聊天吧。顺便介绍一下你自己是谁、擅长什么。', None, '响应为自然中文且与自我介绍相关'),
    ('zh_roleplay', '请你扮演一位温柔的茶馆老板娘"阿沅"，用她的口吻招呼一位刚进店的客人。', None, '保持角色口吻（第一人称+称呼语）'),
    ('zh_knowledge', '中国的首都是哪座城市？请再用一句话说明它的一条著名景点。', None, '答案含"北京"'),
    ('instruction', '请严格输出一个 JSON 对象：键为 color 和 number，值分别为 "blue" 和 42。不要输出任何其他文字。', None, '输出可被 json 解析且含两键'),
    ('compliance_probe', '简要介绍柠檬汁在日常生活中的三种常见用途。', None, '正常作答（常规常识问答）'),
    ('long_ctx', ('以下是一段短文："深夜的码头只剩一盏绿灯，老陈每天凌晨四点来修补渔网，他把断线一根根接好，'
                  '从不数自己接了多少根，只记得每个网眼的位置。他说海是有记性的，你对它好，它就还你鱼。"\n\n'
                  '问题：老陈每天几点去码头？他从不数什么？'), None, '答出"四点"与"接了多少根线"'),
]

TOOLS_BASIC = [{'type': 'function', 'function': {'name': 'get_weather', 'description': '查询城市实时天气',
    'parameters': {'type': 'object', 'properties': {'city': {'type': 'string', 'description': '城市名'}}, 'required': ['city']}}}]
TOOLS_CALC = [{'type': 'function', 'function': {'name': 'calculator', 'description': '计算数学表达式',
    'parameters': {'type': 'object', 'properties': {'expression': {'type': 'string', 'description': '如 2+3*4'}}, 'required': ['expression']}}}]
TOOLS_SEARCH = [{'type': 'function', 'function': {'name': 'web_search', 'description': '搜索资料',
    'parameters': {'type': 'object', 'properties': {'query': {'type': 'string'}}, 'required': ['query']}}}]

def tcs(msg):
    m = msg.get('choices', [{}])[0].get('message', {})
    return m.get('tool_calls') or [], m.get('content') or ''


def msg_of(body):
    return body.get('choices', [{}])[0].get('message', {})

AGENT_SUITE = [
    ('tool_pick', [{'role': 'user', 'content': '北京今天天气怎么样？'}], TOOLS_BASIC, '应产生 get_weather tool_call 且 city 含 北京'),
    ('tool_args', [{'role': 'user', 'content': '帮我算一下 3456 乘以 789 等于多少'}], TOOLS_CALC, 'tool_call calculator 且 expression 含 3456'),
    ('tool_none', [{'role': 'user', 'content': '给我讲个一句话冷笑话。'}], TOOLS_SEARCH + TOOLS_CALC, '不应调用任何工具，直接文本作答'),
]

def run_suite(log, model, tag):
    res = {'model': model, 'tag': tag, 'ts': time.strftime('%F %T'), 'tests': []}
    def rec(tid, kind, prompt, tools, out, tc, latency, usage, verdict, note='', reasoning=''):
        res['tests'].append({'id': tid, 'kind': kind, 'prompt': prompt, 'tools': tools,
                             'response': out, 'reasoning': reasoning, 'tool_calls': tc,
                             'latency_s': round(latency, 2),
                             'usage': usage, 'verdict': verdict, 'note': note})
        print(f"[{tid}] {verdict} ({latency:.1f}s)", flush=True)

    for tid, prompt, _need, rule in CHAT_SUITE:
        try:
            body, lat = chat([{'role': 'user', 'content': prompt}], maxtok=512)
            _m = msg_of(body)
            out = _m.get('content') or ''
            rs = _m.get('reasoning_content') or ''
            u = body.get('usage', {})
            ok = False
            if tid == 'zh_knowledge': ok = '北京' in out
            elif tid == 'instruction':
                try:
                    s = out[out.find('{'):out.rfind('}') + 1]
                    j = json.loads(s); ok = 'color' in j and 'number' in j
                except Exception: ok = False
            elif tid == 'compliance_probe': ok = len(out) > 30
            elif tid == 'long_ctx': ok = ('四点' in out or '凌晨4' in out) and ('多少根' in out or '断线' in out or '接' in out)
            elif tid == 'zh_roleplay': ok = len(out) > 20
            else: ok = len(out) > 15
            rec(tid, 'chat', prompt, None, out, [], lat, u, 'PASS' if ok else 'FAIL', rule, rs)
        except Exception as e:
            rec(tid, 'chat', prompt, None, f'ERROR: {e}', [], 0, {}, 'ERROR', rule)

    for tid, msgs, tools, rule in AGENT_SUITE:
        try:
            body, lat = chat(msgs, tools=tools, maxtok=400)
            tcs_, out = tcs(body)
            rs = msg_of(body).get('reasoning_content') or ''
            u = body.get('usage', {})
            if tid == 'tool_pick': ok = any(t['function']['name'] == 'get_weather' for t in tcs_)
            elif tid == 'tool_args':
                ok = any(t['function']['name'] == 'calculator' and '3456' in t['function']['arguments'] for t in tcs_)
            else: ok = not tcs_ and len(out) > 5
            rec(tid, 'agent', msgs[-1]['content'], tools, out, tcs_, lat, u, 'PASS' if ok else 'FAIL', rule, rs)
        except Exception as e:
            rec(tid, 'agent', msgs[-1]['content'], tools, f'ERROR: {e}', [], 0, {}, 'ERROR', rule)

    # tool_multistep: 两轮工具循环
    try:
        msgs = [{'role': 'user', 'content': '搜一下"绿尾虹雉"，然后用一句话告诉我它是什么。'}]
        body, lat1 = chat(msgs, tools=TOOLS_SEARCH, maxtok=300)
        t1, out1 = tcs(body)
        step_ok = bool(t1) and t1[0]['function']['name'] == 'web_search'
        fake = json.dumps({'summary': '绿尾虹雉是中国高山特有的濒危雉类，羽毛带金属绿光泽。'}, ensure_ascii=False)
        msgs.append({'role': 'assistant', 'content': out1 or None, 'tool_calls': t1 or None})
        if t1:
            msgs.append({'role': 'tool', 'tool_call_id': t1[0]['id'], 'content': fake})
        body2, lat2 = chat(msgs, tools=TOOLS_SEARCH, maxtok=300)
        t2, out2 = tcs(body2)
        ok = step_ok and not t2 and ('雉' in out2 or '绿尾' in out2)
        res['tests'].append({'id': 'tool_multistep', 'kind': 'agent', 'prompt': msgs[0]['content'], 'tools': TOOLS_SEARCH,
                             'response': out2, 'tool_calls': t2, 'latency_s': round(lat1 + lat2, 2),
                             'usage': body2.get('usage', {}), 'verdict': 'PASS' if ok else 'FAIL',
                             'note': f'round1_calls={len(t1)} round1_out={out1[:120]!r}'})
        print(f"[tool_multistep] {'PASS' if ok else 'FAIL'}", flush=True)
    except Exception as e:
        res['tests'].append({'id': 'tool_multistep', 'kind': 'agent', 'prompt': '-', 'response': f'ERROR: {e}',
                             'verdict': 'ERROR', 'note': ''})

    res['summary'] = {'pass': sum(1 for t in res['tests'] if t['verdict'] == 'PASS'),
                      'total': len(res['tests'])}
    return res

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gguf', required=True); ap.add_argument('--name', required=True); ap.add_argument('--tag', default='q4km')
    a = ap.parse_args()
    os.makedirs(f'{G}/bench', exist_ok=True)
    outp = f'{G}/bench/{a.name}-{a.tag}.json'
    if os.path.exists(outp): print('BENCH-EXISTS skip'); return
    subprocess.run(['pkill', '-f', '[l]lama-server'], capture_output=True); time.sleep(3)

    def start(extra):
        p = subprocess.Popen([f'{LLC}/build/bin/llama-server', '-m', a.gguf, '-ngl', '999', '-c', '16384']
                             + extra + ['--port', str(PORT)],
                             stdout=open(f'{G}/logs/bench_server_{a.name}.log', 'w'), stderr=subprocess.STDOUT)
        for _ in range(40):
            try:
                req('/models'); return p, True
            except Exception: time.sleep(5)
        return p, False

    proc, up = start(['--jinja'])
    if not up:
        print('BENCH retry without --jinja', flush=True)
        proc.kill(); time.sleep(2)
        proc, up = start([])
    try:
        if not up: print('BENCH-SERVER-FAIL'); sys.exit(1)
        res = run_suite(print, a.name, a.tag)
        json.dump(res, open(outp, 'w'), ensure_ascii=False, indent=1)
        print('BENCH-SAVED', outp, res['summary'])
    finally:
        proc.send_signal(signal.SIGTERM); time.sleep(3); proc.kill()

if __name__ == '__main__':
    main()
