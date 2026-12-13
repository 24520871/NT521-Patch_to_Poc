"""Nhóm vm_manage (chạy trên HOST, miễn phí) — quản lý vòng đời VM QEMU.

Chạy TUẦN TỰ 1 VM/lần. Dùng snapshot sạch để reset nhanh (tự phục hồi trước mỗi lần thử PoC).
"""

from __future__ import annotations

import base64
import os
import re
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pexpect
import yaml


@dataclass
class _VMSession:
    bug_id: str
    child: pexpect.spawn
    prompt: str = r"(?m)^[^\r\n]*[#\$]\s*$"
    shared_dir: Path | None = None
    guest_work_dir: str = "/tmp/poc_work"


_CURRENT_SESSION: _VMSession | None = None
_DEFAULT_CONFIG: dict[str, Any] = {}


def load_project_config(config_path: str = "config/config.yaml") -> dict[str, Any]:
    """Đọc file cấu hình nếu tồn tại, trả về dict rỗng nếu chưa có."""
    global _DEFAULT_CONFIG
    p = Path(config_path)
    if p.is_file():
        with p.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
            if isinstance(data, dict):
                _DEFAULT_CONFIG = data
                return data
    return _DEFAULT_CONFIG


def set_default_config(config: dict[str, Any]) -> None:
    """Cho phép caller truyền config đã load sẵn vào vm_manage."""
    global _DEFAULT_CONFIG
    _DEFAULT_CONFIG = config or {}


def get_active_session() -> _VMSession | None:
    """Trả về phiên QEMU đang mở (nếu có)."""
    return _CURRENT_SESSION


def _resolve_bug_artifacts(bug_id: str, cfg: dict[str, Any]) -> tuple[Path, Path, Path | None]:
    """Tìm đường dẫn bzImage, rootfs.img, và shared_dir (nếu có)."""
    paths_cfg = cfg.get("paths", {})
    build_dir = Path(paths_cfg.get("build_dir", "./env/build"))
    snapshots_dir = Path(paths_cfg.get("snapshots_dir", build_dir / "snapshots"))

    candidates_kernel = [
        snapshots_dir / bug_id / "bzImage",
        build_dir / bug_id / "bzImage",
        build_dir / "bzImage",
    ]
    candidates_rootfs = [
        snapshots_dir / bug_id / "rootfs.img",
        build_dir / bug_id / "rootfs.img",
        build_dir / "rootfs.img",
    ]
    candidates_shared = [
        snapshots_dir / bug_id / "shared",
        build_dir / "shared",
    ]

    bzimage = next((p for p in candidates_kernel if p.is_file()), candidates_kernel[0])
    rootfs = next((p for p in candidates_rootfs if p.is_file()), candidates_rootfs[0])
    shared_dir = next((p for p in candidates_shared if p.is_dir()), None)
    return bzimage, rootfs, shared_dir


def start_vm(bug_id: str) -> str:
    """Boot QEMU cho bug_id TỪ snapshot sạch (qua serial, không mạng, gdbstub -s)."""
    global _CURRENT_SESSION

    if _CURRENT_SESSION is not None and _CURRENT_SESSION.child.isalive():
        stop_vm()

    cfg = _DEFAULT_CONFIG or load_project_config()
    vm_cfg = cfg.get("vm", {})

    qemu_bin = vm_cfg.get("qemu_bin", "qemu-system-x86_64")
    memory = str(vm_cfg.get("memory", "2G"))
    smp = str(vm_cfg.get("smp", 2))
    enable_kvm = bool(vm_cfg.get("enable_kvm", True)) and os.path.exists("/dev/kvm")
    serial_timeout = int(vm_cfg.get("serial_timeout_sec", 30))

    bzimage, rootfs, shared_dir = _resolve_bug_artifacts(bug_id, cfg)
    if not bzimage.is_file():
        return f"ERROR: Không tìm thấy bzImage cho {bug_id} tại {bzimage}"
    if not rootfs.is_file():
        return f"ERROR: Không tìm thấy rootfs.img cho {bug_id} tại {rootfs}"

    cmdline = (
        "console=ttyS0 root=/dev/ram earlyprintk=serial nokaslr oops=panic "
        "panic_on_warn=1 kasan.fault=panic"
    )

    args = [
        "-m", memory,
        "-smp", smp,
        "-kernel", str(bzimage),
        "-append", cmdline,
        "-nographic",
        "-serial", "mon:stdio",
        "-nic", "none",
        "-s",
    ]

    if enable_kvm:
        args.insert(0, "-enable-kvm")

    # Phân biệt initramfs (cpio/gz) và ổ đĩa raw/qcow2 theo magic bytes:
    # gzip = 1f 8b, cpio newc = "070701". rootfs của dự án luôn là cpio.gz.
    with open(rootfs, "rb") as _f:
        _head = _f.read(6)
    is_initramfs = _head[:2] == b"\x1f\x8b" or _head == b"070701"
    if is_initramfs:
        args.extend(["-initrd", str(rootfs)])
    else:
        args.extend(["-drive", f"file={rootfs},format=raw,if=ide"])

    if shared_dir is not None:
        args.extend([
            "-fsdev", f"local,id=fsdev0,path={shared_dir},security_model=mapped-xattr",
            "-device", "virtio-9p-pci,fsdev=fsdev0,mount_tag=hostshare",
        ])

    cmd_str = f"{shlex.quote(qemu_bin)} " + " ".join(shlex.quote(a) for a in args)
    child = pexpect.spawn(cmd_str, encoding="utf-8", codec_errors="replace", timeout=serial_timeout)

    # Dấu nhắc shell đầu tiên của BusyBox ash hay bị escape ANSI (ESC[6n) và các dòng
    # log kernel muộn (vd "input: ... Mouse") in đè lên, nên regex đòi dòng kết thúc
    # bằng #/$ không khớp -> boot_failed flaky. Khắc phục: chờ boot lắng rồi ép một PS1
    # marker cố định, và match marker KHÔNG neo cuối dòng (kệ rác in sau marker).
    marker = "KREPRODY> "          # marker runtime (shell ghép từ 2 chuỗi, xem dưới)
    prompt_regex = re.escape(marker)

    # B1: đồng bộ với lúc /init báo rootfs sẵn sàng (chuỗi sạch, luôn in ra trước shell).
    try:
        child.expect(r"K-REPRO rootfs ready", timeout=max(serial_timeout, 25))
    except pexpect.TIMEOUT as exc:
        tail = (child.before or "")[-1500:]
        child.close(force=True)
        return f"ERROR: Boot VM timeout (init chưa sẵn sàng) cho {bug_id}: {exc}\nTail log:\n{tail}"
    except pexpect.EOF as exc:
        tail = (child.before or "")[-1500:]
        return f"ERROR: QEMU thoát sớm khi boot {bug_id}: {exc}\nTail log:\n{tail}"

    # B2: ép PS1 marker cố định. Tách chuỗi để ECHO của lệnh (KRE''PRODY> ) KHÔNG chứa
    # marker -> expect không khớp nhầm dòng echo. Thử lại vài lần phòng shell đọc input chậm.
    time.sleep(0.5)
    established = False
    for _ in range(6):
        child.sendline("export PS1='KRE''PRODY> '")
        try:
            child.expect(prompt_regex, timeout=4)
            established = True
            break
        except pexpect.TIMEOUT:
            continue
        except pexpect.EOF as exc:
            tail = (child.before or "")[-1500:]
            return f"ERROR: QEMU thoát sớm khi boot {bug_id}: {exc}\nTail log:\n{tail}"
    if not established:
        tail = (child.before or "")[-1500:]
        child.close(force=True)
        return f"ERROR: Boot VM timeout (không ép được PS1) cho {bug_id}\nTail log:\n{tail}"
    # Xả hết marker lặp còn tồn trong buffer để expect sau không khớp nhầm prompt cũ.
    while True:
        try:
            child.expect(prompt_regex, timeout=1)
        except (pexpect.TIMEOUT, pexpect.EOF):
            break

    _CURRENT_SESSION = _VMSession(
        bug_id=bug_id,
        child=child,
        prompt=prompt_regex,
        shared_dir=shared_dir,
    )

    # Chuẩn bị thư mục làm việc trong VM và mount virtio-9p nếu có
    child.sendline(f"mkdir -p {_CURRENT_SESSION.guest_work_dir}")
    child.expect(prompt_regex, timeout=10)
    if shared_dir is not None:
        child.sendline("mkdir -p /mnt/host && mount -t 9p -o trans=virtio hostshare /mnt/host 2>/dev/null || true")
        child.expect(prompt_regex, timeout=10)

    return f"OK: VM started for {bug_id} (kvm={enable_kvm})"


def reset_vm(bug_id: str) -> str:
    """Nạp lại snapshot sạch TRƯỚC mỗi lần thử PoC (bộ nhớ luôn giống nhau)."""
    stop_msg = stop_vm()
    start_msg = start_vm(bug_id)
    return f"RESET [{bug_id}]: {stop_msg} -> {start_msg}"


def stop_vm() -> str:
    """Tắt VM hiện tại, giải phóng tiến trình QEMU."""
    global _CURRENT_SESSION
    if _CURRENT_SESSION is None:
        return "OK: Không có VM nào đang chạy."

    child = _CURRENT_SESSION.child
    bug_id = _CURRENT_SESSION.bug_id
    _CURRENT_SESSION = None

    try:
        if child.isalive():
            # Thoát QEMU monitor qua Ctrl-A rồi x
            child.send("\x01x")
            try:
                child.expect(pexpect.EOF, timeout=5)
            except Exception:
                child.terminate(force=True)
    finally:
        if child.isalive():
            child.close(force=True)

    return f"OK: VM stopped for {bug_id}"


def compile_and_upload(source: str, filename: str) -> str:
    """Biên dịch PoC TĨNH trên host rồi đẩy binary vào VM; trả compile_log."""
    safe_name = Path(filename).name
    if not safe_name.endswith(".c"):
        safe_name = f"{safe_name}.c"
    stem = Path(safe_name).stem

    host_build_dir = Path("/tmp/k_repro_poc")
    host_build_dir.mkdir(parents=True, exist_ok=True)

    src_path = host_build_dir / safe_name
    bin_path = host_build_dir / stem

    src_path.write_text(source, encoding="utf-8")

    proc = subprocess.run(
        ["gcc", "-static", "-O2", "-Wall", str(src_path), "-o", str(bin_path)],
        capture_output=True,
        text=True,
        timeout=60,
    )

    compile_log = (proc.stderr or "") + (f"\n{proc.stdout}" if proc.stdout else "")
    if proc.returncode != 0:
        return f"COMPILE_FAILED (rc={proc.returncode}):\n{compile_log.strip()}"

    if not bin_path.is_file():
        return "COMPILE_FAILED: Không tạo được file binary sau khi gcc chạy."

    session = _CURRENT_SESSION
    if session is None or not session.child.isalive():
        return (
            f"COMPILE_OK (chưa upload vì VM chưa chạy): binary tại {bin_path}\n"
            f"{compile_log.strip()}"
        ).strip()

    guest_bin = f"{session.guest_work_dir}/{stem}"
    child = session.child

    # Nếu có thư mục chia sẻ virtio-9p đã mount ở /mnt/host
    if session.shared_dir is not None:
        session.shared_dir.mkdir(parents=True, exist_ok=True)
        shared_bin = session.shared_dir / stem
        shared_bin.write_bytes(bin_path.read_bytes())
        child.sendline(f"cp /mnt/host/{shlex.quote(stem)} {shlex.quote(guest_bin)} && chmod +x {shlex.quote(guest_bin)}")
        child.expect(session.prompt, timeout=15)
        return f"UPLOAD_OK (virtio-9p): {guest_bin}\n{compile_log.strip()}".strip()

    # Ngược lại: đẩy qua base64 theo từng chunk nhỏ qua serial
    b64_data = base64.b64encode(bin_path.read_bytes()).decode("ascii")
    b64_tmp = f"{guest_bin}.b64"

    child.sendline(f": > {shlex.quote(b64_tmp)}")
    child.expect(session.prompt, timeout=10)

    chunk_size = 768
    for i in range(0, len(b64_data), chunk_size):
        chunk = b64_data[i : i + chunk_size]
        child.sendline(f"printf '%s' {shlex.quote(chunk)} >> {shlex.quote(b64_tmp)}")
        child.expect(session.prompt, timeout=15)

    child.sendline(
        f"base64 -d {shlex.quote(b64_tmp)} > {shlex.quote(guest_bin)} "
        f"&& rm -f {shlex.quote(b64_tmp)} && chmod +x {shlex.quote(guest_bin)}"
    )
    child.expect(session.prompt, timeout=20)

    return f"UPLOAD_OK (base64): {guest_bin}\n{compile_log.strip()}".strip()