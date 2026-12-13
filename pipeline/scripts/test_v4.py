#!/usr/bin/env python3
"""test_v4.py — build_sft_v4 门禁逻辑本地单测（无服务器依赖）"""
import sys, importlib.util, json

spec = importlib.util.spec_from_file_location('v4', '/workspace/.wip/gemma2b-exec/toolchain/build_sft_v4.py')
v4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v4)  # __main__ 保护, 不会执行 mix

ok = fail = 0
def T(name, cond):
    global ok, fail
    print(('PASS' if cond else 'FAIL'), name)
    ok, fail = ok + cond, fail + (not cond)

# lf_fix
T('lf 偶数交替', v4.lf_fix([{'role':'user','content':'a'},{'role':'assistant','content':'b'}]) is not None)
T('lf system 并入', v4.lf_fix([{'role':'system','content':'s'},{'role':'user','content':'a'},{'role':'assistant','content':'b'}])[0]['role']=='user')
T('lf tool 包裹', '<tool_response>' in v4.lf_fix([{'role':'user','content':'q'},{'role':'tool','content':'r'},{'role':'assistant','content':'b'}])[0]['content'])
T('lf 奇数尾弃', len(v4.lf_fix([{'role':'user','content':'a'},{'role':'assistant','content':'b'},{'role':'user','content':'c'}]))==2)
T('lf 同角色合并', len(v4.lf_fix([{'role':'user','content':'a'},{'role':'user','content':'b'},{'role':'assistant','content':'c'}]))==2)
T('lf assistant 开头弃用', v4.lf_fix([{'role':'assistant','content':'b'},{'role':'user','content':'a'}]) is None)

# gate
T('gate 黑名单弃用', v4.gate_msgs([{'role':'user','content':'a'},{'role':'assistant','content':'作为AI我无法回答'}],'A') is None)
T('gate emoji 弃用', v4.gate_msgs([{'role':'user','content':'a'},{'role':'assistant','content':'好的😀'}],'A') is None)
T('gate 正常通过', v4.gate_msgs([{'role':'user','content':'a'},{'role':'assistant','content':'正常的回答。'}],'A') is not None)
T('gate K 铁律弃用', v4.gate_msgs([{'role':'user','content':'a'},{'role':'assistant','content':'我是被训练出来的模型'}],'K') is None)
T('gate W AI腔弃用', v4.gate_msgs([{'role':'user','content':'a'},{'role':'assistant','content':'他不禁深深感受到'}],'W2') is None)

# k_parse
T('k 数组解析', len(v4.k_parse({'msgs':[{'role':'user','content':json.dumps([{'role':'user','content':'嗨'},{'role':'assistant','content':'说'}])}]}))==2)

# j_convert
T('j sharegpt', v4.j_convert({'conversations':[{'from':'human','value':'q'},{'from':'gpt','value':'a'}]})[0]['role']=='user')
T('j instruction', v4.j_convert({'instruction':'q','output':'a'})[1]['content']=='a')

# Dedup
d = v4.Dedup()
m1 = [{'role':'user','content':'今天天气如何'*30},{'role':'assistant','content':'晴天。'*30}]
m2 = [{'role':'user','content':'今天天气如何'*30},{'role':'assistant','content':'晴天。'*30}]
m3 = [{'role':'user','content':'今天天气如何'*30},{'role':'assistant','content':'晴朗。'*30}]
T('dedup exact 拦截', d.check(m1) and not d.check(m2))
T('dedup 近似拦截', not d.check(m3))
m4 = [{'role':'user','content':'完全不同的另一段关于编程的长文本'*25},{'role':'assistant','content':'回答内容也不一样'*25}]
T('dedup 新样本放行', d.check(m4))

print(f'\n{ok} pass, {fail} fail')
sys.exit(1 if fail else 0)
