import json, time, threading, urllib.request, sys

URL = 'http://127.0.0.1:8090/v1/chat/completions'
N = 8
res = {}

def one(i):
    body = {'messages': [{'role': 'user', 'content': f'写一个 Python 函数 solve_{i}(n)，判断 n 是否为快乐数，并解释复杂度。用中文。'}],
            'max_tokens': 400, 'temperature': 0.7}
    t0 = time.time()
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    d = json.load(urllib.request.urlopen(req, timeout=900))
    res[i] = (d['usage']['completion_tokens'], time.time() - t0)

ths = [threading.Thread(target=one, args=(i,)) for i in range(N)]
t0 = time.time()
[t.start() for t in ths]; [t.join() for t in ths]
wall = time.time() - t0
tok = sum(c for c, _ in res.values())
print(f'N={N} wall={wall:.1f}s tokens={tok} aggregate={tok/wall:.1f} t/s')
