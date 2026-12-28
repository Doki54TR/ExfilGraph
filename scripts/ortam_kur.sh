#!/usr/bin/env bash
# Kalıcı proje ortamı: WSL dosya sisteminde, OneDrive dışında. Tekrar çalıştırmak güvenlidir.
# Kullanım (WSL, proje klasöründen): bash scripts/ortam_kur.sh
# Önkoşul: sudo apt install python3-venv
set -euo pipefail
ROOT=$(dirname "$(dirname "$(realpath "$0")")")
VENV="$HOME/exfilgraph/.venv"
mkdir -p "$(dirname "$VENV")"
python3 -m venv "$VENV"
# CPU derlemesi önce kurulur; PyPI'deki Linux sürümü GB'larca CUDA paketi indirir.
"$VENV/bin/pip" install -q "$(grep '^torch==' "$ROOT/requirements.txt")" --index-url https://download.pytorch.org/whl/cpu
"$VENV/bin/pip" install -q -r "$ROOT/requirements.txt" -r "$ROOT/sim/requirements.txt"
"$VENV/bin/pip" check
"$VENV/bin/python" -W ignore -c "import torch, torch_geometric, aioquic; from torch_geometric.nn import TGNMemory; print('hazır:', torch.__version__, torch_geometric.__version__)"
echo "Ortam: $VENV"
