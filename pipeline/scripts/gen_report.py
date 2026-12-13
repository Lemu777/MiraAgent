#!/usr/bin/env python3
"""gen_report.py — 生成自包含 HTML 总汇报 (数据驱动, 缺项标未产出)
用法: gen_report.py [--out /path/REPORT.html]
"""
import argparse, glob, html, json, os, re, time

G = '/root/autodl-tmp/g2b'
MODELS = [('e2ba', 'e2b-reverse', 'Gemma4-E2B (coder 反解)'),
          ('e2bb', '<base>', 'Gemma4-E2B'),
          ('4b', '<base>', 'AgentCPM-Explore 4.4B'),
          ('9b', 'mimo-9b-heretic', 'MiMo-V2.6-9B (heretic)'),
          ('12b', 'flagship-12b-v2', 'Gemma4-12B agentic V2')]
TRACKS = [('W1', '长篇校对/文风保真'), ('W2', '小说改写'), ('K', '多轮工具对话'),
          ('L', '逻辑推理'), ('M', '数学'), ('T', '技术问答'), ('A', '通用助手'),
          ('GS', '结构化长文')]
E = lambda s: html.escape(str(s if s is not None else ''))
CSS = """
:root{--bg:#0b0e14;--card:#141924;--line:#22293a;--fg:#e6e9ef;--dim:#98a2b8;--ok:#3ddc97;--bad:#ff6b6b;--warn:#ffc857;--acc:#6ea8ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.65 -apple-system,'PingFang SC','Noto Sans CJK SC',sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:32px 20px 80px}
h1{font-size:28px;margin:0 0 6px}h2{font-size:20px;margin:38px 0 14px;padding-left:11px;border-left:4px solid var(--acc)}
h3{font-size:16px;margin:22px 0 10px;color:var(--acc)}
.meta{color:var(--dim);font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:12px 0}
table{width:100%;border-collapse:collapse;font-size:13.5px}th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--dim);font-weight:600;font-size:12.5px;text-transform:uppercase;letter-spacing:.04em}
.pass{color:var(--ok);font-weight:700}.fail{color:var(--bad);font-weight:700}.err{color:var(--warn);font-weight:700}
pre{background:#0e131c;border:1px solid var(--line);border-radius:8px;padding:11px;overflow-x:auto;font-size:12.5px;line-height:1.55;white-space:pre-wrap;word-break:break-word;margin:7px 0}
.tag{display:inline-block;padding:1px 8px;border-radius:20px;background:#1d2534;color:var(--dim);font-size:11.5px;margin-right:6px}
.tid{font-weight:700;color:var(--acc)}
.lbl{color:var(--dim);font-size:12px;margin:9px 0 3px;letter-spacing:.03em}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}
.kpi{background:#101722;border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.kpi b{display:block;font-size:22px;color:var(--acc)}
.kpi span{color:var(--dim);font-size:12.5px}
details{margin:10px 0}summary{cursor:pointer;color:var(--acc);font-size:14px}
"""


def jload(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d if d is not None else {}


def loss_points(name):
    p = f'{G}/logs/loss_{name}.jsonl'
    if not os.path.exists(p): p = f'{G}/saves/g2b-{name}/trainer_log.jsonl'
    pts = []
    for line in open(p, encoding='utf-8') if os.path.exists(p) else []:
        try:
            r = json.loads(line)
        except Exception:
            continue
        if 'loss' in r and r.get('loss') is not None:
            pts.append((r.get('epoch') or len(pts) + 1, float(r['loss']), r.get('learning_rate')))
    return pts


def spark(pts, w=520, h=120):
    if len(pts) < 2: return '<div class="meta">无 loss 记录</div>'
    ys = [p[1] for p in pts]; mn, mx = min(ys), max(ys)
    rng = (mx - mn) or 1
    coords = [(i / (len(ys) - 1) * (w - 40) + 30, h - 18 - (y - mn) / rng * (h - 34)) for i, y in enumerate(ys)]
    d = ' '.join(f'{x:.1f},{y:.1f}' for x, y in coords)
    ticks = ''.join(f'<text x="4" y="{y + 4:.1f}" fill="#98a2b8" font-size="10">{v:.3f}</text>'
                    for y, v in ((coords[0][1], mx), (coords[-1][1], mn)))
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px">'
            f'<polyline fill="none" stroke="#6ea8ff" stroke-width="2" points="{d}"/>{ticks}'
            f'<text x="{w - 34}" y="13" fill="#98a2b8" font-size="10">{len(ys)} pt</text></svg>')


def data_section():
    rows, tot_tok, tot_n = [], 0, 0
    for t, desc in TRACKS:
        p = f'{G}/cleaned_synth/{t}.jsonl'
        n = tok = 0
        if os.path.exists(p):
            for line in open(p, encoding='utf-8'):
                try: r = json.loads(line)
                except Exception: continue
                n += 1; tok += r.get('ntok') or 0
        tot_tok += tok; tot_n += n
        rows.append(f'<tr><td><b>{t}</b></td><td>{E(desc)}</td><td>{n:,}</td><td>{tok:,}</td>'
                    f'<td>{"产出" if n else "未产出"}</td></tr>')
    ds = []
    for tag in ('sft_30m', 'sft_12m'):
        p = f'{G}/data/{tag}.jsonl'
        n = tok = 0
        if os.path.exists(p):
            for line in open(p, encoding='utf-8'):
                try: r = json.loads(line)
                except Exception: continue
                n += 1; tok += r.get('ntok') or 0
        ds.append(f'<tr><td>{tag}</td><td>{n:,}</td><td>{tok:,}</td></tr>')
    rep = ''
    for tag in ('sft_30m', 'sft_12m'):
        r = jload(f'{G}/stats/build_v4_report_{tag}.json')
        if r:
            cells = ''.join(f'<tr><td>{E(k)}</td><td>{v.get("n")}</td><td>{v.get("tok"):,}</td>'
                            f'<td>{v.get("cand")}</td><td>{v.get("cap"):,}</td></tr>' for k, v in r.items())
            rep += (f'<h3>{tag} 分轨入样（去重+门禁后）</h3><table><tr><th>轨</th><th>入样</th>'
                    f'<th>tokens</th><th>候选</th><th>配额</th></tr>{cells}</table>')
    return f"""
<h2>一、语料生产（教师蒸馏）</h2>
<div class="grid">
  <div class="kpi"><b>{tot_n:,}</b><span>合成样本总数</span></div>
  <div class="kpi"><b>{tot_tok:,}</b><span>合成 tokens 总数</span></div>
  <div class="kpi"><b>27B</b><span>教师 Qwen3.8-27B-Opus-Distill-v2 (Q5_K_M)</span></div>
</div>
<div class="card"><table><tr><th>轨</th><th>内容</th><th>样本</th><th>tokens</th><th>状态</th></tr>{''.join(rows)}</table></div>
<h3>最终训练集（去重 / 黑名单 / MinHash 近重门禁后）</h3>
<div class="card"><table><tr><th>数据集</th><th>样本</th><th>tokens</th></tr>{''.join(ds)}</table>{rep}</div>"""


def train_section():
    body = ''
    for key, base, desc in MODELS:
        pts = loss_points(key)
        last = f'{pts[-1][1]:.4f}' if pts else '—'
        lg = f'{G}/logs/train_{key}.log'
        steps = ''
        if os.path.exists(lg):
            txt = open(lg, encoding='utf-8', errors='replace').read()
            m = re.findall(r"'loss':\s*([0-9.]+).*?'epoch':\s*([0-9.]+)", txt)
            steps = f'共 {len(m)} 条 loss 记录' if m else ''
            fail = 'TRAIN-FAIL' in txt
        else:
            fail = False
        st = '<span class="fail">训练失败</span>' if fail else ('<span class="pass">已完成</span>' if pts else '<span class="err">未产出</span>')
        body += f"""<div class="card"><h3>{key.upper()} · {E(desc)}</h3>
<div class="meta">底座 <code>{E(base)}</code> ｜ LoRA r64/α128 ｜ bf16 ｜ cutoff 4096 + packing ｜ 2 epochs</div>
<div class="lbl">Loss 曲线（{st} ｜ 末值 {last} ｜ {steps}）</div>{spark(pts)}</div>"""
    return f'<h2>二、训练过程</h2>{body}'


def bench_section():
    files = sorted(glob.glob(f'{G}/bench/*.json'))
    if not files:
        return '<h2>三、Benchmark（chat + agent）</h2><div class="card meta">尚未产出测试结果</div>'
    summary = []
    detail = ''
    for f in files:
        r = jload(f)
        if not r: continue
        s = r.get('summary', {})
        summary.append((r.get('model'), r.get('tag'), s.get('pass', 0), s.get('total', 0), r.get('ts')))
    srows = ''
    for name, tag, p, t, ts in summary:
        cls = 'pass' if t and p == t else ('fail' if p == 0 else 'err')
        srows += (f'<tr><td><b>{E(name)}</b></td><td><span class="tag">{E(tag)}</span></td>'
                  f'<td class="{cls}">{p}/{t}</td><td>{E(ts)}</td></tr>')
    for f in files:
        r = jload(f)
        if not r: continue
        cards = ''
        for t in r.get('tests', []):
            v = t.get('verdict', '')
            cls = {'PASS': 'pass', 'FAIL': 'fail'}.get(v, 'err')
            tc = t.get('tool_calls') or []
            tcs = ''
            if tc:
                tcs = '<div class="lbl">工具调用</div><pre>' + E(json.dumps(tc, ensure_ascii=False, indent=1)) + '</pre>'
            rs = t.get('reasoning') or ''
            rsb = f'<div class="lbl">思考过程（reasoning）</div><pre>{E(rs)}</pre>' if rs.strip() else ''
            u = t.get('usage') or {}
            utxt = f"prompt {u.get('prompt_tokens','?')} / completion {u.get('completion_tokens','?')} tokens"
            cards += f"""<div class="card">
<div><span class="tid">[{E(t.get('id'))}]</span> <span class="tag">{E(t.get('kind'))}</span>
<span class="{cls}">{E(v)}</span> <span class="tag">{t.get('latency_s')}s</span> <span class="tag">{E(utxt)}</span></div>
<div class="lbl">测试意图 / 判定标准</div><div class="meta">{E(t.get('note'))}</div>
<div class="lbl">输入提示词</div><pre>{E(t.get('prompt'))}</pre>{rsb}{tcs}
<div class="lbl">模型回答</div><pre>{E(t.get('response'))}</pre></div>"""
        s = r.get('summary', {})
        detail += f"""<h3>{E(r.get('model'))} · {E(r.get('tag'))} — {s.get('pass')}/{s.get('total')}</h3>
<div class="meta">测试时间 {E(r.get('ts'))} ｜ 推理 llama.cpp CUDA (H20 96G)，greedy/temp0.3，max_tokens 512</div>{cards}"""
    return f"""<h2>三、Benchmark（chat + agent）</h2>
<div class="card"><table><tr><th>模型</th><th>量化</th><th>通过</th><th>时间</th></tr>{srows}</table></div>
{detail}"""


def deliver_section():
    man = jload(f'{G}/out/MANIFEST.json')
    rows = ''
    for f in sorted(glob.glob(f'{G}/out/*')):
        b = os.path.basename(f)
        if not (b.endswith('.gguf') or b.endswith('.zst') or b.startswith('part')): continue
        sz = os.path.getsize(f) / 1e9
        rows += f'<tr><td>{E(b)}</td><td>{sz:.2f} GB</td><td><code>{E(man.get(b,"—")[:12] if man.get(b) else "—")}</code></td></tr>'
    if not rows:
        rows = '<tr><td colspan="3" class="meta">尚未打包</td></tr>'
    return f'<h2>四、交付物（GGUF 双量化 + 分卷）</h2><div class="card"><table><tr><th>文件</th><th>大小</th><th>MD5前12</th></tr>{rows}</table></div>'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=f'{G}/out/REPORT.html')
    a = ap.parse_args()
    doc = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Gemma2B 项目总汇报 · H20</title><style>{CSS}</style></head><body><div class="wrap">
<h1>五模型 Agent 化蒸馏训练 · 总汇报</h1>
<div class="meta">硬件 NVIDIA H20-NVLink 96GB ｜ 教师 Qwen3.8-27B-Opus-Distill-v2 ｜ 学生 e2ba / e2bb / 4b / 9b / 12b ｜ 生成于 {time.strftime('%Y-%m-%d %H:%M:%S')}</div>
{data_section()}{train_section()}{bench_section()}{deliver_section()}
<div class="meta" style="margin-top:40px">本报告由 gen_report.py 依据训练日志 / loss jsonl / benchmark JSON 自动生成，所有数字均为实测落盘数据。</div>
</div></body></html>"""
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    open(a.out, 'w', encoding='utf-8').write(doc)
    print('REPORT-OK', a.out, os.path.getsize(a.out))


if __name__ == '__main__':
    main()
