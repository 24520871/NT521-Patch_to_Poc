#!/usr/bin/env bash
# build_rootfs.sh — tạo rootfs BusyBox tối giản (initramfs), shell trên serial, KHÔNG mạng.
# Chạy trong WSL2. SKELETON.
set -euo pipefail

# TODO Stage 5:
# 1) Lấy BusyBox (tĩnh) — build hoặc dùng gói có sẵn.
# 2) Dựng cây initramfs: /bin (busybox + symlink), /dev, /proc, /sys, /init.
# 3) /init: mount proc/sys/devtmpfs; mở shell trên /dev/ttyS0; KHÔNG cấu hình mạng.
#    (tùy chọn) mount virtio-9p share để nhận binary PoC từ host không cần mạng.
# 4) Đóng gói:  find . | cpio -H newc -o | gzip > env/build/rootfs.img
#
# Rootfs CHUNG cho mọi lỗi (không phụ thuộc bug_id).

echo "[build_rootfs] TODO: tao env/build/rootfs.img (BusyBox, serial shell, no network)"
