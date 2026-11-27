#!/usr/bin/env bash
# K-REPRO — Stage 0 setup (chạy TRONG Ubuntu/WSL2, KHÔNG chạy trên PowerShell).
# Idempotent: chạy lại nhiều lần an toàn. Kiểm môi trường + cài gói + dựng venv.
#
#   bash env/setup_stage0.sh
#
set -euo pipefail

say() { printf '\n==== %s ====\n' "$1"; }
ok()  { printf '  [OK]  %s\n' "$1"; }
warn(){ printf '  [!!]  %s\n' "$1"; }

say "1/5  Kiểm /dev/kvm (tăng tốc QEMU)"
if [ -e /dev/kvm ]; then
  ok "/dev/kvm có"
  if [ -r /dev/kvm ] && [ -w /dev/kvm ]; then
    ok "quyền đọc/ghi /dev/kvm OK"
  else
    warn "không có quyền RW /dev/kvm → chạy: sudo usermod -aG kvm \$USER rồi mở lại WSL"
  fi
else
  warn "KHÔNG có /dev/kvm → QEMU sẽ chạy TCG (chậm 5–20×). Đặt vm.enable_kvm=false trong config."
  warn "Bật nested virt: tạo %UserProfile%\\.wslconfig với [wsl2] nestedVirtualization=true rồi wsl --shutdown"
fi

say "2/5  CPU hỗ trợ ảo hóa?"
if egrep -qc '(vmx|svm)' /proc/cpuinfo; then
  ok "CPU có cờ vmx/svm"
else
  warn "CPU không lộ vmx/svm trong WSL → KVM khó chạy"
fi

say "3/5  Cài gói hệ thống (apt)"
PKGS="build-essential bc flex bison libelf-dev libssl-dev ccache qemu-system-x86 busybox-static gdb cpio python3-venv python3-pip git"
sudo apt-get update -qq
sudo apt-get install -y $PKGS
ok "đã cài: $PKGS"

say "4/5  Python venv + requirements"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  ok "tạo .venv"
else
  ok ".venv đã có"
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt
ok "đã cài requirements.txt"

say "5/5  Kiểm khóa API + config"
if [ -n "${DEEPSEEK_API_KEY:-}" ]; then
  ok "DEEPSEEK_API_KEY đã set (độ dài ${#DEEPSEEK_API_KEY})"
else
  warn "DEEPSEEK_API_KEY CHƯA set → chạy: export DEEPSEEK_API_KEY=sk-...  (nên thêm vào ~/.bashrc)"
fi
if [ -f config/config.yaml ]; then
  ok "config/config.yaml có"
else
  warn "thiếu config/config.yaml → cp config/config.example.yaml config/config.yaml"
fi

say "XONG Stage 0"
echo "Nếu mọi mục [OK] (trừ KVM có thể bỏ qua) → môi trường sẵn sàng sang Stage 1."
