#!/usr/bin/env bash
# MiraAgent sub-agent one-shot setup.
# Goal: run the LARGEST MiraAgent build the host can handle — GPU-first with
# partial layer offload when VRAM is tight — so delegatable sub-tasks run on
# free local compute instead of paid API tokens.
#
# Auto: detect hardware (NVIDIA/ROCm/Apple/Intel/CPU) -> pick largest fit ->
# install llama.cpp -> download + MD5-verify GGUF -> launch OpenAI-compatible server.
#
# Usage:
#   bash setup.sh                       # full auto
#   bash setup.sh --dry-run             # print plan only, touch nothing
#   bash setup.sh --model Mira-12B --quant q4_k_m   # override auto-pick
#   bash setup.sh --ngl 20              # force partial GPU offload layers
#   bash setup.sh --port 8901
#
# Platforms: Linux x86_64 (CUDA/ROCm/Vulkan/CPU), WSL2, macOS (Apple Silicon / Intel).
# Windows native: run inside WSL2 (`wsl --install`), or see SKILL.md manual path.
set -euo pipefail

REPO="Lemu777/MiraAgent"
REL="${MIRA_RELEASE:-v1.0.0}"
DL="https://github.com/${REPO}/releases/download/${REL}"
API="https://api.github.com/repos/ggml-org/llama.cpp/releases/latest"
MODELS_DIR="${MIRA_MODELS_DIR:-$HOME/models}"
BIN_DIR="$HOME/.local/bin"
API_KEY="mira-local"
PORT=8756
DRY=0
FORCE_MODEL="" FORCE_QUANT="" FORCE_NGL=""

say() { printf '\033[1;36m[mira]\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m[mira:FAIL]\033[0m %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --model) FORCE_MODEL="$2"; shift ;;
    --quant) FORCE_QUANT="$2"; shift ;;
    --ngl)   FORCE_NGL="$2"; shift ;;
    --port)  PORT="$2"; shift ;;
    *) die "unknown arg: $1" ;;
  esac; shift
done

[ "$(uname -s)" = "Darwin" ] || [ "$(uname -s)" = "Linux" ] || \
  die "Native Windows unsupported here. Use WSL2: wsl --install, then re-run inside it."

# ---------- 1. Hardware detection ----------
detect() {
  GPU_KIND="cpu"; VRAM_MB=0; RAM_KB=0
  if command -v nvidia-smi >/dev/null 2>&1; then
    GPU_KIND="cuda"
    VRAM_MB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | sort -n | tail -1)
    VRAM_MB=${VRAM_MB:-0}
  elif command -v rocm-smi >/dev/null 2>&1 && rocm-smi >/dev/null 2>&1; then
    GPU_KIND="rocm"
    VRAM_MB=$(rocm-smi --showvramsize 2>/dev/null | grep -oE '[0-9]+' | sort -n | tail -1)
    VRAM_MB=${VRAM_MB:-8000}
  elif [ "$(uname -s)" = "Darwin" ]; then
    GPU_KIND="metal"
    RAM_KB=$(sysctl -n hw.memsize | awk '{print int($1/1024)}')
    VRAM_MB=$(( RAM_KB * 60 / 100 / 1024 ))   # safe share of unified memory
  elif command -v lspci >/dev/null 2>&1 && lspci 2>/dev/null | grep -qiE 'arc|iris xe|data center gpu'; then
    GPU_KIND="vulkan"; VRAM_MB=8000           # conservative estimate for Intel dGPUs
  fi
  if [ "$(uname -s)" = "Linux" ]; then
    RAM_MB=$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo)
  else
    RAM_MB=$(( RAM_KB / 1024 ))
  fi
}

# ---------- 2. Largest-fit model selection ----------
# Resident weight sizes (MB). Partial offload reserves ~800 MB for KV@8k + activations;
# GPU share under 40% of layers is slower than the next build down, so we skip it.
try_fit() { # $1=model-tag $2=q4-weight $3=q5-weight $4=layers
  if   [ $BUDGET -ge $(( $3 + 1800 )) ]; then MODEL="Mira-$1"; QUANT="q5_k_m"; NGL=99
  elif [ $BUDGET -ge $(( $2 + 1500 )) ]; then MODEL="Mira-$1"; QUANT="q4_k_m"; NGL=99
  elif [ $BUDGET -ge $(( $2 * 30 / 100 )) ]; then
    MODEL="Mira-$1"; QUANT="q4_k_m"
    NGL=$(( $4 * BUDGET / ( $2 + 800 ) ))
    [ $NGL -gt $(( $4 - 4 )) ] && NGL=$(( $4 - 4 ))
    [ $NGL -lt $(( $4 * 45 / 100 )) ] && return 1
  else return 1; fi
  return 0
}

pick() {
  if [ -n "$FORCE_MODEL" ]; then
    MODEL="$FORCE_MODEL"; QUANT="${FORCE_QUANT:-q4_k_m}"
    if [ -n "$FORCE_NGL" ]; then NGL="$FORCE_NGL"
    elif [ "$GPU_KIND" = "cpu" ]; then NGL=0; else NGL=99; fi
    return
  fi
  if [ "$GPU_KIND" = "cpu" ]; then
    # CPU-only: largest build that stays responsive (~>2 tok/s needs <=9B)
    if   [ "$RAM_MB" -ge 16000 ]; then MODEL="Mira-9B"
    elif [ "$RAM_MB" -ge 8000 ];  then MODEL="Mira-4B"
    else MODEL="Mira-E2B-v2"; fi
    QUANT="q4_k_m"; NGL=0; return
  fi
  BUDGET=$(( VRAM_MB * 95 / 100 - 1200 )); [ "$BUDGET" -lt 0 ] && BUDGET=0
  try_fit 12B 7400 9000 48 && return      # flagship
  try_fit 9B 5700 7000 36 && return
  try_fit 4B 2800 3400 36 && return
  try_fit E2B-v2 3000 3600 26 && return
  # GPU too small even for partial offload -> CPU mode
  if   [ "$RAM_MB" -ge 16000 ]; then MODEL="Mira-9B"
  elif [ "$RAM_MB" -ge 8000 ];  then MODEL="Mira-4B"
  else MODEL="Mira-E2B-v2"; fi
  QUANT="q4_k_m"; NGL=0
  say "GPU budget ${BUDGET}MiB too small for offload; falling back to CPU mode."
}

# ---------- 3. llama.cpp install ----------
install_llamacpp() {
  if command -v llama-server >/dev/null 2>&1; then LLAMA_BIN="$(command -v llama-server)"; say "llama-server already installed: $LLAMA_BIN"; return; fi
  [ -x "$BIN_DIR/llama-server" ] && { LLAMA_BIN="$BIN_DIR/llama-server"; say "llama-server found: $LLAMA_BIN"; return; }
  if [ "$(uname -s)" = "Darwin" ]; then
    say "Installing llama.cpp via Homebrew (Metal)..."
    command -v brew >/dev/null 2>&1 || die "Homebrew missing — install from https://brew.sh then re-run."
    $DRY || { brew install llama.cpp && brew --prefix llama.cpp >/dev/null; }
    LLAMA_BIN="$(brew --prefix llama.cpp 2>/dev/null)/bin/llama-server"
    [ -x "$LLAMA_BIN" ] || LLAMA_BIN="$(command -v llama-server || true)"
    [ -n "$LLAMA_BIN" ] || die "brew install failed."
    return
  fi
  say "Fetching llama.cpp release index..."
  assets=$(curl -sfL "$API" | grep -oE '"name": *"llama-[A-Za-z0-9.+-]*\.zip"' | sed 's/"name": *"//;s/"$//') \
    || die "cannot reach GitHub API (network?)."
  case "$GPU_KIND" in
    cuda)   prio="cuda vulkan x64";;   # vulkan = runtime fallback
    rocm)   prio="vulkan x64";;        # vulkan covers AMD well
    vulkan) prio="vulkan x64";;
    *)      prio="x64";;
  esac
  asset=""
  for pat in $prio; do
    asset=$(printf '%s\n' "$assets" | grep -E "bin-ubuntu.*${pat}.*x64\.zip" | grep -v rocm | sort -V | tail -1)
    [ -n "$asset" ] && break
  done
  [ -n "$asset" ] || die "no matching llama.cpp build for this platform."
  say "Selected llama.cpp build: $asset"
  $DRY && return
  mkdir -p "$BIN_DIR" /tmp/mira-llamacpp
  curl -fL -C - -o /tmp/mira-llamacpp/lc.zip "https://github.com/ggml-org/llama.cpp/releases/latest/download/$asset"
  unzip -oq /tmp/mira-llamacpp/lc.zip -d /tmp/mira-llamacpp/x
  LLAMA_BIN=$(find /tmp/mira-llamacpp/x -name llama-server -type f | head -1)
  [ -n "$LLAMA_BIN" ] || die "llama-server not found in zip."
  ln -sf "$LLAMA_BIN" "$BIN_DIR/llama-server"
  "$BIN_DIR/llama-server" --version >/dev/null 2>&1 \
    || die "binary fails to run (missing GPU runtime libs). If a CUDA build was chosen but drivers are broken, re-run to retry, or install Vulkan/CPU build manually."
}

# ---------- 4. GGUF download + verify ----------
fetch_gguf() {
  GGUF="${MODEL}-${QUANT}.gguf"
  OUT="$MODELS_DIR/$GGUF"
  say "Plan: $MODEL $QUANT -> $OUT ($( [ "$NGL" = 0 ] && echo CPU || echo "GPU ngl=$NGL" ))"
  $DRY && return
  [ -f "$OUT" ] && { say "GGUF already present: $OUT"; return; }
  mkdir -p "$MODELS_DIR"
  curl -sfL "$DL/PARTS_MD5.txt" -o "$MODELS_DIR/PARTS_MD5.txt" || die "cannot fetch PARTS_MD5.txt (check release tag $REL)."
  vols=$(grep -oE "${GGUF}\.part-[0-9]+" "$MODELS_DIR/PARTS_MD5.txt" | sort -u)
  [ -n "$vols" ] || die "$GGUF not listed in release $REL."
  for v in $vols; do
    [ -f "$MODELS_DIR/$v" ] || { say "downloading $v"; curl -fL -C - -o "$MODELS_DIR/$v" "$DL/$v"; }
  done
  ( cd "$MODELS_DIR" && md5sum -c <(grep -E "${GGUF}\.part-[0-9]+" PARTS_MD5.txt) ) \
    || die "MD5 mismatch — delete the bad volume and re-run."
  cat "$MODELS_DIR"/"$GGUF".part-* > "$OUT"
  rm -f "$MODELS_DIR"/"$GGUF".part-*
  say "joined + MD5-verified: $OUT"
}

# ---------- 5. Launch ----------
SUMMARY() {
  cat <<EOF

─────────────────────────────────────────────────────
 MiraAgent local compute node ready
   endpoint : $1/v1  (OpenAI-compatible)
   api key  : $API_KEY
   model    : $MODEL ($QUANT, $( [ "$NGL" = 0 ] && echo CPU || echo "$GPU_KIND, ngl=$NGL" ))
   log      : ~/.cache/mira-server.log
 smoke test:
   curl -s $1/v1/chat/completions -H "Content-Type: application/json" \\
     -H "Authorization: Bearer $API_KEY" \\
     -d '{"model":"mira","messages":[{"role":"user","content":"用一句话总结《合同法》和民法典的关系"}],"temperature":0.4}'
 stop it later: pkill -f "llama-server.*$PORT"
─────────────────────────────────────────────────────
EOF
}

launch() {
  $DRY && return
  BASE="http://127.0.0.1:${PORT}"
  if curl -sf --max-time 2 "$BASE/health" >/dev/null 2>&1; then
    say "server already healthy at $BASE — reusing it."; SUMMARY "$BASE"; return
  fi
  if command -v lsof >/dev/null 2>&1 && lsof -i ":$PORT" >/dev/null 2>&1; then
    PORT=$((PORT+1)); BASE="http://127.0.0.1:${PORT}"; say "port busy, switched to $PORT"
  fi
  CTX=16384; [ "$NGL" != 99 ] && CTX=8192
  EXTRA=""
  if [ "$NGL" = 0 ]; then
    CORES=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)
    EXTRA="--threads $(( CORES > 4 ? CORES / 2 : 2 ))"
  fi
  mkdir -p "$HOME/.cache"
  nohup "$LLAMA_BIN" -m "$OUT" --port "$PORT" --host 127.0.0.1 --jinja \
    -c "$CTX" -ngl "$NGL" $EXTRA --api-key "$API_KEY" \
    > "$HOME/.cache/mira-server.log" 2>&1 &
  for i in $(seq 1 120); do
    curl -sf --max-time 2 "$BASE/health" >/dev/null 2>&1 && { say "server is up."; SUMMARY "$BASE"; return; }
    sleep 1
  done
  tail -20 "$HOME/.cache/mira-server.log" >&2 || true
  die "server not healthy in 120s — see log above (OOM? lower --ngl or use a smaller build)."
}

detect
pick
say "hardware: GPU=$GPU_KIND ${VRAM_MB}MiB, RAM=${RAM_MB}MiB"
say "selected: $MODEL $QUANT, ngl=$NGL  (largest fit for this host)"
[ "$DRY" = 1 ] && { say "dry-run: stopping before install/download/launch."; exit 0; }
install_llamacpp
fetch_gguf
launch
