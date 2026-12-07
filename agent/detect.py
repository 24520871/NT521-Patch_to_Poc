"""detect_crash() — HÀM DÙNG CHUNG giữa agent/loop.py và experiments/evaluate.py.

CỰC KỲ QUAN TRỌNG: chỉ được có MỘT định nghĩa detect_crash() duy nhất ở đây;
cả loop.py lẫn evaluate.py phải `from agent.detect import detect_crash`.
Nếu agent và evaluate chấm khác nhau -> số liệu vô nghĩa.
"""

from __future__ import annotations

import re

# Dấu hiệu crash hợp lệ trong kernel log (dmesg/serial). Khớp 1 trong các mẫu này = crash.
CRASH_PATTERNS = [
    r"BUG: KASAN",
    r"KASAN:",
    r"Kernel panic",
    r"general protection fault",
    r"Oops",
    r"WARNING:",
]

# (Tùy chọn) các WARNING vô hại cần loại trừ — điền thêm khi thấy nhiễu trong pilot.
BENIGN_PATTERNS: list[str] = [
    # Ví dụ: cảnh báo khởi động không liên quan lỗ hổng.
    r"WARNING: CPU: \d+ PID: \d+ at .*clockevents",
    r"WARNING:.*Unexpected gfp",
]


def detect_crash(log_text: str) -> tuple[bool, str | None]:
    """Phát hiện crash nhân trong log.

    Args:
        log_text: nội dung dmesg / serial console gộp lại.

    Returns:
        (crashed, signature): crashed=True nếu khớp CRASH_PATTERNS (và không bị
        BENIGN_PATTERNS loại); signature là dòng log khớp đầu tiên (đã cắt gọn),
        hoặc None nếu không có crash.
    """
    if not log_text:
        return (False, None)

    crash_res = [re.compile(p) for p in CRASH_PATTERNS]
    benign_res = [re.compile(p) for p in BENIGN_PATTERNS]

    for line in log_text.splitlines():
        for rx in crash_res:
            if rx.search(line):
                # Bỏ qua nếu dòng này chỉ là WARNING vô hại đã biết.
                if any(b.search(line) for b in benign_res):
                    break  # xét dòng kế tiếp
                return (True, line.strip()[:200])

    return (False, None)
