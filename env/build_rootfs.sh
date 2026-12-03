#!/usr/bin/env bash
# build_rootfs.sh — tạo rootfs BusyBox tối giản (initramfs), shell trên serial ttyS0, KHÔNG mạng.
#
# Chạy trong WSL2.  Rootfs CHUNG cho mọi lỗi (không phụ thuộc bug_id).
#
#   bash env/build_rootfs.sh
#
# Ra: env/build/rootfs.img  (initramfs cpio.gz).  Ghi đè BUILD_DIR qua env nếu cần.
set -euo pipefail

BUILD_DIR="${BUILD_DIR:-./env/build}"
OUT_IMG="${BUILD_DIR}/rootfs.img"
# Thư mục stage tạm (dựng cây initramfs rồi đóng gói).
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/krepro-rootfs.XXXXXX")"
trap 'rm -rf "${STAGE}"' EXIT

die(){ echo "[build_rootfs] LỖI: $*" >&2; exit 1; }
say(){ echo "[build_rootfs] $*"; }

for t in cpio gzip; do
  command -v "$t" >/dev/null 2>&1 || die "thiếu '$t' → 'bash env/setup_stage0.sh'"
done

# --- 1) Lấy BusyBox TĨNH -----------------------------------------------------
# Ưu tiên busybox hệ thống nếu là bản static; nếu không, dùng /bin/busybox của gói
# busybox-static. BUSYBOX=path để chỉ định thủ công.
BUSYBOX="${BUSYBOX:-}"
if [ -z "${BUSYBOX}" ]; then
  for cand in /bin/busybox /usr/bin/busybox "$(command -v busybox 2>/dev/null || true)"; do
    [ -n "${cand}" ] && [ -x "${cand}" ] && { BUSYBOX="${cand}"; break; }
  done
fi
[ -n "${BUSYBOX}" ] && [ -x "${BUSYBOX}" ] || die "không thấy busybox → sudo apt install busybox-static (hoặc đặt BUSYBOX=...)"
# Cảnh báo nếu busybox KHÔNG tĩnh (initramfs không có libc động → sẽ lỗi lúc boot).
if command -v file >/dev/null 2>&1 && ! file -L "${BUSYBOX}" | grep -q "statically linked"; then
  say "CẢNH BÁO: ${BUSYBOX} có thể KHÔNG phải static → cài busybox-static cho chắc."
fi
say "dùng busybox: ${BUSYBOX}"

# --- 2) Dựng cây initramfs ---------------------------------------------------
mkdir -p "${STAGE}"/{bin,sbin,proc,sys,dev,tmp,mnt,root,poc}
cp "${BUSYBOX}" "${STAGE}/bin/busybox"
chmod +x "${STAGE}/bin/busybox"
# Tạo symlink cho mọi applet (sh, mount, ls, dmesg, gcc KHÔNG có — PoC nạp dạng binary).
( cd "${STAGE}/bin" && for app in sh mount umount ls cat echo dmesg sleep mkdir mount \
      mknod ln cp mv rm chmod id uname head tail grep ps kill dd base64; do
    ln -sf busybox "${app}"
  done )

# --- 3) /init: mount, mở shell serial, 9p share, KHÔNG mạng ------------------
cat > "${STAGE}/init" <<'INIT'
#!/bin/sh
export PATH=/bin:/sbin
/bin/busybox mount -t proc     none /proc
/bin/busybox mount -t sysfs    none /sys
/bin/busybox mount -t devtmpfs none /dev 2>/dev/null
# Nạp PoC từ host qua virtio-9p (KHÔNG cần mạng). Tag '9p_poc' khớp make_snapshot.sh.
/bin/busybox mount -t 9p -o trans=virtio,version=9p2000.L 9p_poc /poc 2>/dev/null \
  && echo "[init] mounted 9p share -> /poc" \
  || echo "[init] no 9p share (chạy không có -virtfs cũng OK)"
echo "[init] K-REPRO rootfs ready (no network). Shell trên ttyS0."
# Shell trên serial. setsid+ctty để job control hoạt động.
exec /bin/busybox setsid -c /bin/sh
INIT
chmod +x "${STAGE}/init"

# --- 4) Đóng gói initramfs ---------------------------------------------------
mkdir -p "${BUILD_DIR}"
say "đóng gói → ${OUT_IMG}"
( cd "${STAGE}" && find . -print0 | cpio --null -H newc -o --quiet ) | gzip -9 > "${OUT_IMG}"
say "XONG: ${OUT_IMG} ($(du -h "${OUT_IMG}" | cut -f1))"
say "Tiếp: build_kernel.sh <bug> <sha> rồi make_snapshot.sh <bug>."
