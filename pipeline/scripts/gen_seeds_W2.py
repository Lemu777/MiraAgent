#!/usr/bin/env python3
"""gen_seeds_W2.py — W2 写作轨需求种子: 题材×人群×情感核 组合生成 800 条创作需求指令"""
import json, random, itertools

THEMES = ['搬进老小区的第一天', '最后一班夜班公交', '修表铺的黄昏', '菜市场收摊后', '旧楼拆迁前最后一夜',
          '父亲的老吉他', '理发店转学', '冬夜急诊室', '小学同学会', '当铺柜台', '渔港凌晨三点',
          '火车硬座过夜', '出租屋漏水', '葬礼后的第一顿饭', '高考成绩公布那天', '工厂倒闭前最后一班',
          '祖屋除夕', '夜市摊收摊', '复读的春天', '婚礼前夜', '退休教师的最后一年', '快递站的双十一']
PEOPLE = ['一个刚失业的中年男人', '一个独居的年轻女护工', '一个沉默的少年', '一位开小卖部的寡妇',
          '一个假释出狱的修车工', '一个在城里带孙子的老人', '一个失聪的面包师', '一个跑长途的卡车司机',
          '一个替补席上的女足球员', '一个改行的京剧武生', '一个还债的年轻会计', '一个失眠的夜班编辑']
CORES = ['失去之后才看见的温柔', '不肯说出口的原谅', '迟到的告别', '两个陌生人无声的互助',
         '身份悬殊的旧情', '无法挽回的一次错过', '被误读多年的善意', '一次有代价的挺身而出',
         '对施害者的理解', '以物代语的和解', '明知无用仍要做的坚持', '聚散中意外的守约']
TAILS = ['不要煽情', '克制一点', '第一人称', '用第二人称', '多写天气', '短句为主', '结尾留在日常动作上',
         '全文不要出现情绪词', '2000 字左右', '1500 字左右']

rng = random.Random(11)
seen = set()
out = []
while len(out) < 800:
    t = f"写一个短篇：{rng.choice(THEMES)}。主角是{rng.choice(PEOPLE)}，核心是{rng.choice(CORES)}。{rng.choice(TAILS)}，{rng.choice(TAILS)}。"
    if t in seen:
        continue
    seen.add(t)
    out.append(t)
with open('/workspace/.wip/gemma2b-exec/seeds_W2.jsonl', 'w', encoding='utf-8') as f:
    for i, t in enumerate(out):
        f.write(json.dumps({'id': f'W2S-{i}', 'task': t}, ensure_ascii=False) + '\n')
print('W2 seeds:', len(out))
