#!/usr/bin/env bash
# build_kernel.sh — build nhân CÒN LỖI cho một bug (checkout <commit_fix>^).
# Chạy trong WSL2 (Linux). SKELETON: mới ghi các bước + lệnh mẫu, CHƯA chạy logic thật.
set -euo pipefail

# Tham số: $1 = bug_id, $2 = commit_fix (lấy từ dataset/dataset.csv)
BUG_ID="${1:?can bug_id}"
COMMIT_FIX="${2:?can commit_fix}"

# TODO Stage 5:
# 0) Kiểm môi trường WSL2: command -v gcc make bc flex bison; cài nếu thiếu:
#    sudo apt install build-essential bc flex bison libelf-dev libssl-dev ccache
# 1) Lấy mã nhân (clone 1 lần, tái dùng):  git -C "$KERNEL_SRC" ...
# 2) Checkout BẢN CÒN LỖI:   git -C "$KERNEL_SRC" checkout "${COMMIT_FIX}^"
# 3) Áp config chung:        cp env/kernel.config "$KERNEL_SRC/.config"; make olddefconfig
#    (KASAN inline + DEBUG_INFO DWARF5 + KALLSYMS_ALL; bật subsystem lỗi cần: net/ext4/mm...)
# 4) Build:                  make -j"$(nproc)" bzImage   (giữ lại vmlinux cho GDB/backtrace)
#    Dùng ccache cho nhanh giữa các lỗi.
# 5) Copy ra build_dir:      env/build/<bug_id>/bzImage, vmlinux
#
# LƯU Ý ĐO SỚM: ~16% ca có thể không build/không boot -> chọn dư 3-4 lỗi dự phòng.

echo "[build_kernel] TODO: build bzImage+vmlinux cho $BUG_ID tai ${COMMIT_FIX}^"
