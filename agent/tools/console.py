"""Nhóm console (HOST <-> VM qua serial, miễn phí) — dùng pexpect.

dmesg và output lệnh dùng CHUNG kênh serial ttyS0 (VM không mạng).
"""


def run_cmd(cmd: str, timeout: int = 30) -> str:
    """Chạy lệnh shell trong VM qua serial, chờ output tới prompt kế tiếp.

    TODO Stage 2: gửi cmd qua pexpect child, expect prompt, trả stdout+stderr.
    Cắt theo loop.tool_output_max_chars ở phía gọi (loop.py), không ở đây.
    """
    raise NotImplementedError("TODO Stage 2")


def read_dmesg(lines: int = 100) -> str:
    """Đọc kernel log (nơi KASAN/panic xuất hiện).

    TODO Stage 2: `dmesg | tail -n <lines>` qua run_cmd, hoặc gom trực tiếp từ serial
    (panic in thẳng ra ttyS0). detect_crash() sẽ chấm trên chuỗi trả về.
    """
    raise NotImplementedError("TODO Stage 2")


def send_signal(sig: str) -> str:
    """Gửi tín hiệu ngắt (vd Ctrl-C) khi một lệnh bị kẹt. TODO Stage 2: pexpect sendcontrol."""
    raise NotImplementedError("TODO Stage 2")
