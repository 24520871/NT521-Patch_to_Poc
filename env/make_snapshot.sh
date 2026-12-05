#!/usr/bin/env bash
# make_snapshot.sh — boot nhân của một bug tới shell sạch rồi lưu snapshot để reset nhanh.
#
# Chạy trong WSL2.  Dùng savevm trong qcow2 đính kèm: reset_vm() (agent/tools/vm_manage.py,
# Stage 2) sẽ '-loadvm clean' để quay lại trạng thái "đã boot, shell sẵn sàng" trong vài giây.
#
#   bash env/make_snapshot.sh <bug_id>
#
# Cần: env/build/<bug_id>/bzImage (build_kernel.sh) + env/build/rootfs.img (build_rootfs.sh).
set -euo pipefail

BUG_ID="${1:?cần bug_id}"

BUILD_DIR="${BUILD_DIR:-./env/build}"
SNAP_DIR="${SNAP_DIR:-${BUILD_DIR}/snapshots}"
BZIMAGE="${BUILD_DIR}/${BUG_ID}/bzImage"
ROOTFS="${BUILD_DIR}/rootfs.img"
SNAP_QCOW="${SNAP_DIR}/${BUG_ID}.qcow2"

QEMU="${QEMU_BIN:-qemu-system-x86_64}"
MEM="${MEM:-2G}"
SMP="${SMP:-2}"
SNAP_NAME="${SNAP_NAME:-clean}"              # tên snapshot bên trong qcow2 (loadvm dùng lại)
READY_MARK="${READY_MARK:-K-REPRO rootfs ready}"   # do /init của build_rootfs.sh in ra
TIMEOUT="${SERIAL_TIMEOUT:-90}"              # giây chờ boot tới shell
APPEND="console=ttyS0 root=/dev/ram oops=panic panic_on_warn=1 panic=1 kasan.fault=panic"

die(){ echo "[make_snapshot] LỖI: $*" >&2; exit 1; }
say(){ echo "[make_snapshot] $*"; }

command -v "${QEMU}" >/dev/null 2>&1 || die "thiếu ${QEMU} → 'bash env/setup_stage0.sh'"
command -v qemu-img >/dev/null 2>&1 || die "thiếu qemu-img (gói qemu-utils/qemu-system-x86)"
command -v socat >/dev/null 2>&1 || die "thiếu socat (điều khiển QEMU monitor) → sudo apt install socat"
[ -f "${BZIMAGE}" ] || die "thiếu ${BZIMAGE} → chạy build_kernel.sh ${BUG_ID} <sha> trước"
[ -f "${ROOTFS}" ]  || die "thiếu ${ROOTFS} → chạy build_rootfs.sh trước"

# KVM: bật nếu có /dev/kvm (tắt bằng ENABLE_KVM=0 -> TCG chậm).
KVM_ARGS=()
if [ "${ENABLE_KVM:-1}" != "0" ] && [ -r /dev/kvm ] && [ -w /dev/kvm ]; then
  KVM_ARGS=(-enable-kvm); say "dùng KVM"
else
  say "KHÔNG dùng KVM (TCG, chậm hơn)"
fi

mkdir -p "${SNAP_DIR}"
# qcow2 chỉ làm nơi CHỨA savevm (VM boot từ initramfs, không dùng disk này làm root).
say "tạo qcow2 chứa snapshot: ${SNAP_QCOW}"
qemu-img create -f qcow2 "${SNAP_QCOW}" 256M >/dev/null

WORK="$(mktemp -d "${TMPDIR:-/tmp}/krepro-snap.XXXXXX")"
SERIAL_LOG="${WORK}/serial.log"
MON_SOCK="${WORK}/monitor.sock"
trap 'rm -rf "${WORK}"; [ -n "${QPID:-}" ] && kill "${QPID}" 2>/dev/null || true' EXIT

say "boot QEMU (chờ tối đa ${TIMEOUT}s tới marker: '${READY_MARK}')…"
"${QEMU}" "${KVM_ARGS[@]}" -m "${MEM}" -smp "${SMP}" \
  -kernel "${BZIMAGE}" -initrd "${ROOTFS}" -append "${APPEND}" \
  -drive file="${SNAP_QCOW}",if=virtio,format=qcow2 \
  -nographic -serial "file:${SERIAL_LOG}" \
  -monitor "unix:${MON_SOCK},server,nowait" \
  -nic none -s &
QPID=$!

# Chờ marker "shell sẵn sàng" xuất hiện trong serial log.
waited=0
until grep -q "${READY_MARK}" "${SERIAL_LOG}" 2>/dev/null; do
  kill -0 "${QPID}" 2>/dev/null || die "QEMU thoát sớm — xem log:\n$(cat "${SERIAL_LOG}" 2>/dev/null)"
  [ "${waited}" -ge "${TIMEOUT}" ] && die "quá ${TIMEOUT}s chưa thấy shell. Log cuối:\n$(tail -n 20 "${SERIAL_LOG}" 2>/dev/null)"
  sleep 1; waited=$((waited + 1))
done
say "shell sẵn sàng sau ${waited}s → lưu snapshot '${SNAP_NAME}'"

# HMP qua monitor socket: savevm rồi quit sạch.
# socat mặc định đóng kết nối 0.5s sau EOF stdin (-t 0.5) — savevm (~400 MiB) lâu hơn thế,
# nên dòng 'quit' bị mất và QEMU chạy mãi. -t giữ kết nối tới khi QEMU tự đóng socket sau quit.
SAVEVM_TIMEOUT="${SAVEVM_TIMEOUT:-120}"
printf 'savevm %s\nquit\n' "${SNAP_NAME}" \
  | socat -t "${SAVEVM_TIMEOUT}" - "UNIX-CONNECT:${MON_SOCK}" >/dev/null
wait "${QPID}" 2>/dev/null || true
QPID=""

# Xác nhận snapshot đã ghi vào qcow2.
if qemu-img snapshot -l "${SNAP_QCOW}" | grep -qw "${SNAP_NAME}"; then
  say "XONG: ${SNAP_QCOW} (snapshot '${SNAP_NAME}')"
  say "reset_vm() nạp lại bằng: -drive file=${SNAP_QCOW},if=virtio -loadvm ${SNAP_NAME}"
else
  die "savevm không tạo được snapshot '${SNAP_NAME}' trong ${SNAP_QCOW}"
fi
