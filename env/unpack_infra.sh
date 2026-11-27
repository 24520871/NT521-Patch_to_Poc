#!/usr/bin/env bash
# K-REPRO — Bung HẠ TẦNG nhận từ máy build, rồi KIỂM path khớp dataset.
# Chạy TRONG WSL2, từ GỐC repo:  bash env/unpack_infra.sh <krepro-infra.tar.gz>
#
# Bung thẳng vào env/build/ (giữ layout gốc) rồi đối chiếu với dataset/dataset.csv:
# mỗi bug_id phải có bzImage + snapshot. Vì config.paths để tương đối (./env/build)
# nên bung đúng chỗ là KHỎI sửa config.
set -euo pipefail

say() { printf '\n==== %s ====\n' "$1"; }
ok()  { printf '  [OK]  %s\n' "$1"; }
warn(){ printf '  [!!]  %s\n' "$1"; }
die() { printf '\n  [XX]  %s\n' "$1" >&2; exit 1; }

TARBALL="${1:-}"
[ -n "$TARBALL" ] || die "cách dùng: bash env/unpack_infra.sh <file.tar.gz>"
[ -f "$TARBALL" ] || die "không thấy file: $TARBALL"
[ -f dataset/dataset.csv ] || die "thiếu dataset/dataset.csv — chạy từ GỐC repo, git pull trước."

say "Bung $TARBALL"
tar -xzf "$TARBALL"
ok "đã bung vào env/build/"

say "Kiểm /dev/kvm (máy này cũng cần để chạy nhanh)"
if [ -e /dev/kvm ]; then ok "/dev/kvm có"; else
  warn "KHÔNG có /dev/kvm → QEMU chạy TCG rất chậm. Bật nested virt hoặc đặt vm.enable_kvm=false."
fi

say "Đối chiếu artifact với dataset.csv"
[ -f env/build/rootfs.img ] && ok "rootfs.img" || warn "THIẾU env/build/rootfs.img"

MISS=0; TOTAL=0
# bỏ dòng header; cột 1 = bug_id
while IFS=, read -r bug_id _rest; do
  bug_id="$(echo "$bug_id" | tr -d '[:space:]')"
  [ -z "$bug_id" ] && continue
  [ "$bug_id" = "bug_id" ] && continue    # header
  TOTAL=$((TOTAL+1))
  BZ="env/build/$bug_id/bzImage"
  SNAP="env/build/snapshots/$bug_id.qcow2"
  if [ -f "$BZ" ] && [ -f "$SNAP" ]; then
    ok "$bug_id (bzImage + snapshot)"
  else
    MISS=$((MISS+1))
    [ -f "$BZ" ]   || warn "$bug_id: THIẾU $BZ"
    [ -f "$SNAP" ] || warn "$bug_id: THIẾU $SNAP (có thể tạo lại: bash env/make_snapshot.sh $bug_id)"
  fi
done < dataset/dataset.csv

say "KẾT QUẢ"
if [ "$TOTAL" -eq 0 ]; then
  warn "dataset.csv chưa có lỗi nào (mới header?) — chưa kiểm được gì."
elif [ "$MISS" -eq 0 ]; then
  ok "đủ $TOTAL lỗi. Sẵn sàng: source .venv/bin/activate && make run"
else
  warn "thiếu $MISS/$TOTAL lỗi. Xin Người 1 gói lại, hoặc tạo snapshot thiếu bằng make_snapshot.sh."
fi
