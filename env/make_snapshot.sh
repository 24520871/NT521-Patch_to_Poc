#!/usr/bin/env bash
# make_snapshot.sh — boot nhân của một bug tới trạng thái sạch rồi lưu snapshot để reset nhanh.
# Chạy trong WSL2. SKELETON.
set -euo pipefail

BUG_ID="${1:?can bug_id}"

# Lệnh QEMU mẫu (1 VM/lần). Cần /dev/kvm (WSL2 nested virt); không có -> bỏ -enable-kvm (TCG, chậm).
#   qemu-system-x86_64 -enable-kvm -m 2G -smp 2 \
#     -kernel env/build/${BUG_ID}/bzImage -initrd env/build/rootfs.img \
#     -append "console=ttyS0 root=/dev/ram oops=panic panic_on_warn=1 panic=1 kasan.fault=panic" \
#     -nographic -serial mon:stdio -nic none -s
#
# TODO Stage 5:
# 1) Boot tới khi shell sẵn sàng (ổn định).
# 2) Lưu snapshot sạch: hoặc
#    a) qcow2 overlay: tạo base + overlay (-drive file=overlay.qcow2,backing_file=base), reset = overlay mới; hoặc
#    b) savevm/loadvm qua QEMU monitor.
# 3) Lưu vào snapshots_dir: env/build/snapshots/<bug_id>.qcow2
#
# reset_vm() (agent/tools/vm_manage.py) sẽ nạp lại snapshot này — vài giây, nhanh hơn boot lại.

echo "[make_snapshot] TODO: tao snapshot sach cho $BUG_ID -> env/build/snapshots/${BUG_ID}.qcow2"
