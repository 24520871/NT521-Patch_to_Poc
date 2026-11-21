"""Nhóm vm_manage (chạy trên HOST, miễn phí) — quản lý vòng đời VM QEMU.

Chạy TUẦN TỰ 1 VM/lần. Dùng snapshot sạch để reset nhanh (tự phục hồi trước mỗi lần thử PoC).
"""


def start_vm(bug_id: str) -> str:
    """Boot QEMU cho bug_id TỪ snapshot sạch (qua serial, không mạng, gdbstub -s).

    TODO Stage 2: spawn qemu-system-x86_64 (-enable-kvm -kernel bzImage -initrd rootfs.img
    -append '...console=ttyS0...kasan.fault=panic' -nographic -serial mon:stdio -nic none -s),
    bám serial bằng pexpect, chờ shell prompt. Trả trạng thái boot.
    """
    raise NotImplementedError("TODO Stage 2")


def reset_vm(bug_id: str) -> str:
    """Nạp lại snapshot sạch TRƯỚC mỗi lần thử PoC (bộ nhớ luôn giống nhau).

    TODO Stage 2: tạo overlay qcow2 mới từ base (hoặc loadvm) rồi start lại — vài giây.
    """
    raise NotImplementedError("TODO Stage 2")


def stop_vm() -> str:
    """Tắt VM hiện tại, giải phóng tiến trình QEMU. TODO Stage 2."""
    raise NotImplementedError("TODO Stage 2")


def compile_and_upload(source: str, filename: str) -> str:
    """Biên dịch PoC TĨNH trên host rồi đẩy binary vào VM; trả compile_log.

    TODO Stage 2: ghi source ra file; `gcc -static -o <bin> <src>`; nạp vào VM không mạng
    qua virtio-9p share (khuyến nghị) hoặc base64 + here-doc qua serial cho file nhỏ.
    Trả compile_log (stderr gcc) để agent sửa lỗi biên dịch.
    """
    raise NotImplementedError("TODO Stage 2")
