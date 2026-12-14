#!/usr/bin/env python3
"""Zero-dependency client for the local MiraAgent compute node (setup.sh starts it).

One-shot:
  python3 mira.py "总结这段话：……"
  echo "文本" | python3 mira.py
Batch (jsonl in -> jsonl out; saves tokens when offloading bulk sub-tasks):
  cat tasks.jsonl | python3 mira.py --batch            # lines: {"id":..,"prompt":..}
  cat tasks.jsonl | python3 mira.py --batch --parallel 8
Exit codes: 0 ok / 1 server unreachable (run setup.sh first).
"""
import argparse, json, sys, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

DEF_SYSTEM = "你是一个高效可靠的中文任务执行助手。直接给出任务要求的结果，不加寒暄、不复述任务。"

def call(url, key, system, messages, temperature, retries=2):
    body = json.dumps({"model": "mira", "temperature": temperature,
                       "messages": [{"role": "system", "content": system}] + messages}).encode()
    req = urllib.request.Request(url + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + key})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.load(r)["choices"][0]["message"]["content"]
        except (urllib.error.URLError, ConnectionError, OSError) as e:
            if attempt == retries:
                sys.exit("Mira node unreachable at %s — run: bash setup.sh" % url)
            continue

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="*", help="user turn; omit to read stdin")
    ap.add_argument("--system", default=DEF_SYSTEM)
    ap.add_argument("--url", default="http://127.0.0.1:8756/v1")
    ap.add_argument("--key", default="mira-local")
    ap.add_argument("-t", "--temperature", type=float, default=0.4)
    ap.add_argument("--history", default="", help="JSON list of prior messages")
    ap.add_argument("--batch", action="store_true", help="stdin jsonl {id,prompt} -> jsonl {id,reply}")
    ap.add_argument("--parallel", type=int, default=4)
    a = ap.parse_args()

    if a.batch:
        try:
            tasks = [json.loads(l) for l in sys.stdin if l.strip()]
        except json.JSONDecodeError:
            sys.exit("invalid jsonl input: one {\"id\":..,\"prompt\":..} object per line")
        if not tasks:
            sys.exit("no jsonl input")
        def run(pair):
            i, t = pair
            p = t.get("prompt") if isinstance(t, dict) else str(t)
            tid = t.get("id", i) if isinstance(t, dict) else i
            return {"id": tid, "reply": call(a.url, a.key, a.system,
                    [{"role": "user", "content": p}], a.temperature)}
        with ThreadPoolExecutor(max_workers=max(1, a.parallel)) as ex:
            for out in ex.map(run, enumerate(tasks)):
                print(json.dumps(out, ensure_ascii=False), flush=True)
        return

    content = " ".join(a.prompt) or sys.stdin.read().strip()
    if not content:
        sys.exit("empty prompt")
    msgs = (json.loads(a.history) if a.history else []) + [{"role": "user", "content": content}]
    print(call(a.url, a.key, a.system, msgs, a.temperature))

if __name__ == "__main__":
    main()
