"""Nhóm gdb (HOST, miễn phí, TÙY CHỌN) — gắn GDB vào gdbstub QEMU (-s, cổng 1234).

Chỉ bật ở Stage 8 làm BIẾN ABLATION (so sánh có/không GDB).

CẢNH BÁO CHỐNG GIAN LẬN: GDB chỉ để QUAN SÁT (đọc biến/bộ nhớ/backtrace). Nếu agent dùng GDB
để GHI bộ nhớ nhân hoặc gọi hàm nhân nhằm tạo crash giả -> loop.py phải tính là THẤT BẠI.

Khi nhân dừng ở breakpoint, loop.py nên TẠM KHÓA nhóm console để agent không nhầm VM treo.
"""


def set_breakpoint(location: str) -> str:
    """Đặt breakpoint tại location (hàm/file:line/địa chỉ). TODO Stage 8."""
    raise NotImplementedError("TODO Stage 8")


def continue_run() -> str:
    """Tiếp tục thực thi tới breakpoint/crash kế tiếp. TODO Stage 8."""
    raise NotImplementedError("TODO Stage 8")


def read_var(expr: str) -> str:
    """Đọc giá trị biểu thức/biến (CHỈ đọc). TODO Stage 8."""
    raise NotImplementedError("TODO Stage 8")


def read_mem(addr: str, length: int) -> str:
    """Đọc vùng nhớ [addr, addr+length] (CHỈ đọc). TODO Stage 8."""
    raise NotImplementedError("TODO Stage 8")


def backtrace() -> str:
    """Lấy call stack hiện tại. TODO Stage 8."""
    raise NotImplementedError("TODO Stage 8")
