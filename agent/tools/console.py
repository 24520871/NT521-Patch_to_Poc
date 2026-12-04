"""Nhóm console (HOST <-> VM qua serial, miễn phí) — dùng pexpect.

dmesg và output lệnh dùng CHUNG kênh serial ttyS0 (VM không mạng).
"""

from __future__ import annotations

import pexpect

from agent.tools.vm_manage import get_active_session


def _clean_serial_output(raw: str, cmd: str) -> str:
    """Loại bỏ dòng echo lệnh đầu và dòng prompt cuối cùng nếu có."""
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and cmd.strip() and cmd.strip() in lines[0]:
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines).strip()


def run_cmd(cmd: str, timeout: int = 30) -> str:
    """Chạy lệnh shell trong VM qua serial, chờ output tới prompt kế tiếp."""
    session = get_active_session()
    if session is None or not session.child.isalive():
        return "ERROR: VM chưa chạy. Hãy gọi start_vm trước."

    child = session.child
    child.sendline(cmd)

    try:
        child.expect(session.prompt, timeout=max(1, int(timeout)))
        before = child.before or ""
        return _clean_serial_output(before, cmd)
    except pexpect.TIMEOUT:
        partial = _clean_serial_output(child.before or "", cmd)
        return f"TIMEOUT ({timeout}s) khi chạy lệnh: {cmd}\nOutput tạm thời:\n{partial}"
    except pexpect.EOF:
        partial = _clean_serial_output(child.before or "", cmd)
        return f"EOF: Kết nối serial đóng khi chạy lệnh: {cmd}\nOutput cuối:\n{partial}"


def read_dmesg(lines: int = 100) -> str:
    """Đọc kernel log (nơi KASAN/panic xuất hiện)."""
    n = max(1, int(lines))
    return run_cmd(f"dmesg | tail -n {n}", timeout=15)


def send_signal(sig: str) -> str:
    """Gửi tín hiệu ngắt (vd Ctrl-C) khi một lệnh bị kẹt."""
    session = get_active_session()
    if session is None or not session.child.isalive():
        return "ERROR: VM chưa chạy. Hãy gọi start_vm trước."

    normalized = (sig or "").strip().upper()
    child = session.child

    if normalized in {"SIGINT", "CTRL-C", "CTRL+C", "C", "2"}:
        child.sendcontrol("c")
    elif normalized in {"SIGQUIT", "CTRL-\\", "CTRL+\\", "\\", "3"}:
        child.sendcontrol("\\")
    elif normalized in {"SIGTSTP", "CTRL-Z", "CTRL+Z", "Z", "20"}:
        child.sendcontrol("z")
    elif normalized in {"SIGKILL", "9"}:
        child.sendline("kill -9 -1 2>/dev/null || true")
    else:
        return f"ERROR: Tín hiệu chưa hỗ trợ: {sig}"

    try:
        child.expect(session.prompt, timeout=5)
        return f"OK: Đã gửi {sig} và trở lại prompt."
    except pexpect.TIMEOUT:
        return f"OK: Đã gửi {sig} (chưa thấy prompt mới trong 5s)."