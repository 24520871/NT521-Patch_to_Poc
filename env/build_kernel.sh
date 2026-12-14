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
# GCC >= 13 + cây cũ: Kconfig của cây chỉ tắt -Warray-bounds cho gcc-11/12
# (CC_NO_ARRAY_BOUNDS), nên với CONFIG_WERROR=y gcc-13 báo lỗi giả (vd. tg3.c).
# Upstream sửa bằng 0da6e5fd6c37 "gcc: disable '-Warray-bounds' for gcc-13 too"
# (v6.4). Ở đây áp ĐÚNG chính sách đó qua KCFLAGS, KHÔNG sửa nguồn nhân.
# Chỉ là cảnh báo lúc biên dịch → không ảnh hưởng instrument KASAN.
KCFLAGS="${KCFLAGS:-}"
GCC_MAJOR="$(gcc -dumpversion | cut -d. -f1)"
if [ "${GCC_MAJOR}" -ge 13 ] && ! grep -q '^CONFIG_CC_NO_ARRAY_BOUNDS=y' "${OBJ_DIR}/.config"; then
  KCFLAGS="${KCFLAGS:+${KCFLAGS} }-Wno-array-bounds"
  say "gcc-${GCC_MAJOR}: cây chưa có 0da6e5fd6c37 → KCFLAGS+=-Wno-array-bounds"
fi

say "build bzImage -j${JOBS} (có thể lâu)…"
make -C "${KERNEL_SRC}" O="$(readlink -f "${OBJ_DIR}")" CC="${CC}" KCFLAGS="${KCFLAGS}" \
  -j"${JOBS}" bzImage

cp -f "${OBJ_DIR}/arch/x86/boot/bzImage" "${OUT_DIR}/bzImage"
cp -f "${OBJ_DIR}/vmlinux" "${OUT_DIR}/vmlinux"
say "XONG: ${OUT_DIR}/bzImage (+ vmlinux)"
say "Tiếp: env/make_snapshot.sh ${BUG_ID}  (cần env/build/rootfs.img từ build_rootfs.sh)"
