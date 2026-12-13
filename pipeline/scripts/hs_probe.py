import torch, sys
sys.path.insert(0, "/root/autodl-tmp/g2b/scripts")
from transformers import AutoTokenizer, Gemma3nForConditionalGeneration
tok = AutoTokenizer.from_pretrained("/root/autodl-tmp/g2b/models/e2b-original-mirror")
model = Gemma3nForConditionalGeneration.from_pretrained(
    "/root/autodl-tmp/g2b/models/e2b-original-mirror",
    torch_dtype=torch.bfloat16, device_map="musa" if torch.musa.is_available() else "cpu")
model.eval()
ids = tok("hello", return_tensors="pt").to(model.device)
with torch.no_grad():
    out = model(**ids, output_hidden_states=True)
hs = out.hidden_states
print("TYPE:", type(hs), "LEN:", len(hs))
for i in (0, 5, 19, len(hs) - 1):
    e = hs[i]
    if isinstance(e, (tuple, list)):
        print(i, "TUPLE len", len(e), [tuple(t.shape) for t in e[:3]])
    else:
        print(i, "TENSOR", tuple(e.shape))
