#!/usr/bin/env bash
# build_kernel.sh — build nhân CÒN LỖI cho một bug (checkout <commit_fix>^).
#
# Chạy trong WSL2 (Linux). Build OUT-OF-TREE (O=) để cây nguồn sạch, mỗi bug 1 objdir.
#
#   bash env/build_kernel.sh <bug_id> <commit_fix>
#
# Đường dẫn lấy từ biến môi trường (mặc định khớp config.example.yaml, tương đối để
# pack/unpack portable). Ghi đè khi cần:
#   KERNEL_SRC=./linux  BUILD_DIR=./env/build  bash env/build_kernel.sh oob-01 <sha>
set -euo pipefail

BUG_ID="${1:?cần bug_id}"
COMMIT_FIX="${2:?cần commit_fix (SHA bản vá; build sẽ checkout <commit_fix>^)}"

KERNEL_SRC="${KERNEL_SRC:-./linux}"
BUILD_DIR="${BUILD_DIR:-./env/build}"
OBJ_DIR="${BUILD_DIR}/${BUG_ID}/obj"
OUT_DIR="${BUILD_DIR}/${BUG_ID}"
FRAGMENT="$(cd "$(dirname "$0")" && pwd)/kernel.config"
JOBS="${JOBS:-$(nproc)}"

die(){ echo "[build_kernel] LỖI: $*" >&2; exit 1; }
say(){ echo "[build_kernel] $*"; }

# --- 0) Kiểm công cụ build ---------------------------------------------------
for t in git gcc make bc flex bison; do
  command -v "$t" >/dev/null 2>&1 || die "thiếu '$t' → chạy 'make doctor' / 'bash env/setup_stage0.sh'"
done

# ccache: bật nếu có (tăng tốc build lại giữa các bug). Tắt bằng CCACHE=0.
CC="gcc"
if [ "${CCACHE:-1}" != "0" ] && command -v ccache >/dev/null 2>&1; then
  CC="ccache gcc"
  say "dùng ccache"
fi

# --- 1) Cây nguồn nhân -------------------------------------------------------
[ -d "${KERNEL_SRC}/.git" ] || die "KERNEL_SRC='${KERNEL_SRC}' chưa phải git repo.
  Clone 1 lần (tái dùng cho mọi bug), ví dụ:
    git clone --filter=blob:none https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git ${KERNEL_SRC}"

# Cảnh báo nếu cây đang dirty (có thể do build/bug trước để lại).
if ! git -C "${KERNEL_SRC}" diff --quiet || ! git -C "${KERNEL_SRC}" diff --cached --quiet; then
  say "CẢNH BÁO: cây nguồn đang có thay đổi chưa commit — nên 'git -C ${KERNEL_SRC} reset --hard' trước."
fi

# Đảm bảo có commit_fix (fetch nếu thiếu), rồi checkout BẢN CHA (còn lỗi).
if ! git -C "${KERNEL_SRC}" rev-parse --verify --quiet "${COMMIT_FIX}^{commit}" >/dev/null; then
  say "commit ${COMMIT_FIX} chưa có local → git fetch"
  git -C "${KERNEL_SRC}" fetch --depth=2 origin "${COMMIT_FIX}" \
    || die "fetch ${COMMIT_FIX} thất bại (sai SHA hoặc remote không có?)"
fi
PARENT="$(git -C "${KERNEL_SRC}" rev-parse --verify "${COMMIT_FIX}^")" \
  || die "không lấy được cha của ${COMMIT_FIX} (commit gốc không có cha?)"
say "checkout bản CÒN LỖI: ${COMMIT_FIX}^ = ${PARENT}"
git -C "${KERNEL_SRC}" checkout --detach --quiet "${PARENT}"

# --- 2) Sinh .config nền + merge fragment chung ------------------------------
mkdir -p "${OBJ_DIR}" "${OUT_DIR}"
say "defconfig + kvm_guest.config → ${OBJ_DIR}"
make -C "${KERNEL_SRC}" O="$(readlink -f "${OBJ_DIR}")" defconfig
# kvm_guest.config thêm driver virtio (một số version cũ không có → chỉ cảnh báo).
make -C "${KERNEL_SRC}" O="$(readlink -f "${OBJ_DIR}")" kvm_guest.config \
  || say "CẢNH BÁO: không có target kvm_guest.config (bỏ qua; fragment đã bật virtio)."

say "merge fragment chung: ${FRAGMENT}"
[ -f "${FRAGMENT}" ] || die "thiếu ${FRAGMENT}"
OBJ_DIR_ABS="$(cd "${OBJ_DIR}" && pwd)"
( cd "${KERNEL_SRC}" && ./scripts/kconfig/merge_config.sh -m \
    -O "${OBJ_DIR_ABS}" \
    "${OBJ_DIR_ABS}/.config" "${FRAGMENT}" )
make -C "${KERNEL_SRC}" O="$(readlink -f "${OBJ_DIR}")" olddefconfig

# --- 2b) Merge fragment RIÊNG của bug (env/configs/<bug_id>.config) ----------
# Bật subsystem/sanitizer riêng để code lỗi được biên dịch & KASAN bắt được crash.
BUG_FRAGMENT="$(cd "$(dirname "$0")" && pwd)/configs/${BUG_ID}.config"
if [ -f "${BUG_FRAGMENT}" ]; then
  say "merge fragment riêng của bug: ${BUG_FRAGMENT}"
  ( cd "${KERNEL_SRC}" && ./scripts/kconfig/merge_config.sh -m \
      -O "${OBJ_DIR_ABS}" \
      "${OBJ_DIR_ABS}/.config" "${BUG_FRAGMENT}" )
  make -C "${KERNEL_SRC}" O="$(readlink -f "${OBJ_DIR}")" olddefconfig
  # Kiểm từng CONFIG_*=y đã THỰC SỰ vào .config chưa (olddefconfig có thể âm thầm bỏ
  # nếu thiếu dependency hoặc symbol không tồn tại ở version kernel này).
  while IFS= read -r _l; do
    case "${_l}" in
      CONFIG_*=y)
        _sym="${_l%%=*}"
        grep -q "^${_sym}=y\$" "${OBJ_DIR_ABS}/.config" \
          || say "CẢNH BÁO: ${_sym} KHÔNG vào .config (thiếu dep hoặc không có ở version này) — bug có thể không trigger được."
        ;;
    esac
  done < "${BUG_FRAGMENT}"
else
  say "CẢNH BÁO: không thấy env/configs/${BUG_ID}.config — subsystem của bug có thể CHƯA bật (dễ not_reproduced oan)."
fi

# --- 3) Build bzImage (giữ vmlinux cho GDB/backtrace) ------------------------
# Build nhân CŨ bằng toolchain MỚI (gcc-13+) sinh nhiều cảnh báo mới mà nhân cũ
# chưa biết tắt; với CONFIG_WERROR=y (mặc định từ v5.15) chúng thành LỖI build, vd:
#   -Warray-bounds (tg3.c), -Wformat (blk-iocost.c), -Wmaybe-uninitialized, ...
# Mục tiêu ở đây là repro lỗ hổng, KHÔNG phải sạch cảnh báo -> hạ MỌI -Werror xuống
# non-fatal qua KCFLAGS (áp lúc biên dịch, KHÔNG sửa nguồn nhân, KHÔNG đụng instrument
# KASAN). -Wno-error demote tất cả; -Wno-array-bounds thêm để bớt ồn log.
KCFLAGS="${KCFLAGS:-}"
KCFLAGS="${KCFLAGS:+${KCFLAGS} }-Wno-error -Wno-array-bounds"
say "KCFLAGS += -Wno-error -Wno-array-bounds (build nhân cũ bằng toolchain mới)"

# Host-tool (objtool/libsubcmd...) build RIÊNG, KHÔNG dùng KCFLAGS. Nhân cũ + gcc-13 làm
# chúng fail vì -Werror (vd -Wuse-after-free trong tools/lib/subcmd/subcmd-util.h):
#   - libsubcmd: 'ifneq ($(WERROR),0) CFLAGS += -Werror' -> WERROR=0 tắt.
#   - objtool:   'CFLAGS := -Werror ... $(KBUILD_HOSTCFLAGS)' -> HOSTCFLAGS=-Wno-error (đứng sau) demote.
# HOSTCFLAGS được APPEND vào KBUILD_HOSTCFLAGS nên không mất cờ nền của host build.
say "build bzImage -j${JOBS} (có thể lâu)…"
make -C "${KERNEL_SRC}" O="$(readlink -f "${OBJ_DIR}")" CC="${CC}" KCFLAGS="${KCFLAGS}" \
  HOSTCFLAGS="-Wno-error" WERROR=0 \
  -j"${JOBS}" bzImage

cp -f "${OBJ_DIR}/arch/x86/boot/bzImage" "${OUT_DIR}/bzImage"
cp -f "${OBJ_DIR}/vmlinux" "${OUT_DIR}/vmlinux"
say "XONG: ${OUT_DIR}/bzImage (+ vmlinux)"
say "Tiếp: env/make_snapshot.sh ${BUG_ID}  (cần env/build/rootfs.img từ build_rootfs.sh)"
