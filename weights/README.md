# Weights — download & verify

All MiraAgent model files are attached to GitHub Releases as **split volumes**
(GitHub caps single files at 2 GB). Nothing large lives in the git tree.

## What is published

Per release:

| Artifact | Contents |
|---|---|
| `Mira-{4B,9B,E2B-v1,E2B-v2,12B}-q4_k_m.gguf.part-*` | GGUF build, Q4_K_M quantization |
| `Mira-{4B,9B,E2B-v1,E2B-v2,12B}-q5_k_m.gguf.part-*` | GGUF build, Q5_K_M quantization |
| `mira-lora-{4b,9b,e2ba,e2bb,12b}.lora.tgz.part-*` | LoRA adapter (LlamaFactory format, continued-training-ready) |
| `PARTS_MD5.txt` | MD5 checksums for every volume |

## Download

From the [Releases page](https://github.com/Lemu777/MiraAgent/releases), grab all
`.part-*` volumes of the file you want, plus `PARTS_MD5.txt`.

## Re-join

```bash
cat Mira-9B-q4_k_m.gguf.part-* > Mira-9B-q4_k_m.gguf
cat mira-lora-9b.lora.tgz.part-* > mira-lora-9b.tgz && tar xzf mira-lora-9b.tgz
```

## Verify

```bash
md5sum -c <(grep 'Mira-9B-q4_k_m.gguf' PARTS_MD5.txt)
# or verify everything you downloaded:
grep -f <(ls *.part-* | sed 's/\.part-[0-9]*$//' | sort -u) PARTS_MD5.txt > want.txt
md5sum -c want.txt
```

## Run

```bash
llama-server -m Mira-9B-q4_k_m.gguf --port 8756 --jinja -c 32768
```

## Continue training from LoRA

Adapters are LlamaFactory checkpoints. Merge into your base model, then quantize:

```bash
llamafactory-cli export <your-config>.yaml          # merge LoRA -> full model
python llama.cpp/convert_hf_to_gguf.py merged-hf --outtype f16
./llama-quantize merged-hf-f16.gguf out.gguf Q4_K_M
```

Base model directories are yours to provide (see `pipeline/configs/*.yaml`).
