#!/usr/bin/env bash
# K-REPRO — Đóng gói HẠ TẦNG để ship sang máy khác (kịch bản "mỗi người 1 máy").
# Chạy TRONG WSL2, từ GỐC repo:  bash env/pack_infra.sh [--with-vmlinux] [-o <file.tar.gz>]
#
# Gói gồm (file nhị phân, gitignored — KHÔNG đẩy qua git):
#   env/build/<bug_id>/bzImage        (mỗi lỗi 1 nhân)
#   env/build/rootfs.img              (dùng chung)
#   env/build/snapshots/*.qcow2       (snapshot sạch mỗi lỗi)
#   env/build/<bug_id>/vmlinux        (CHỈ khi --with-vmlinux; nặng, cho GDB/Stage 8)
# dataset.csv KHÔNG nằm trong gói — nó đi qua git.
set -euo pipefail

say() { printf '\n==== %s ====\n' "$1"; }
ok()  { printf '  [OK]  %s\n' "$1"; }
warn(){ printf '  [!!]  %s\n' "$1"; }
die() { printf '\n  [XX]  %s\n' "$1" >&2; exit 1; }

WITH_VMLINUX=0
OUT="krepro-infra.tar.gz"
while [ $# -gt 0 ]; do
  case "$1" in
    --with-vmlinux) WITH_VMLINUX=1; shift ;;
    -o) OUT="${2:?thiếu tên file sau -o}"; shift 2 ;;
    *) die "tham số lạ: $1" ;;
  esac
done

[ -d env/build ] || die "không thấy env/build/ — chạy từ GỐC repo, và build nhân trước (make env)."

say "Thu thập file hạ tầng"
FILES=()
# rootfs dùng chung
if [ -f env/build/rootfs.img ]; then FILES+=("env/build/rootfs.img"); ok "rootfs.img"; else warn "thiếu env/build/rootfs.img"; fi
# bzImage theo từng lỗi
while IFS= read -r -d '' f; do FILES+=("$f"); done < <(find env/build -mindepth 2 -name bzImage -print0 2>/dev/null)
# snapshots
if [ -d env/build/snapshots ]; then
  while IFS= read -r -d '' f; do FILES+=("$f"); done < <(find env/build/snapshots -name '*.qcow2' -print0 2>/dev/null)
fi
# vmlinux (tùy chọn)
if [ "$WITH_VMLINUX" -eq 1 ]; then
  while IFS= read -r -d '' f; do FILES+=("$f"); done < <(find env/build -mindepth 2 -name vmlinux -print0 2>/dev/null)
  ok "kèm vmlinux (GDB/Stage 8)"
else
  warn "BỎ vmlinux (mặc định). Thêm --with-vmlinux khi cần GDB/ablation."
fi

[ "${#FILES[@]}" -gt 0 ] || die "không tìm thấy artifact nào trong env/build/ — đã build chưa?"

NB=$(find env/build -mindepth 2 -name bzImage 2>/dev/null | wc -l)
NS=$(find env/build/snapshots -name '*.qcow2' 2>/dev/null | wc -l || echo 0)
say "Đóng gói ($NB bzImage, $NS snapshot) -> $OUT"
tar -czf "$OUT" "${FILES[@]}"
ok "xong: $(du -h "$OUT" | cut -f1)  ($OUT)"
echo
echo "Chuyển $OUT qua Google Drive / USB / scp (KHÔNG commit)."
echo "Máy nhận:  bash env/unpack_infra.sh $OUT"
