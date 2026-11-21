"""detect_crash() — HÀM DÙNG CHUNG giữa agent/loop.py và experiments/evaluate.py.

CỰC KỲ QUAN TRỌNG: chỉ được có MỘT định nghĩa detect_crash() duy nhất ở đây;
cả loop.py lẫn evaluate.py phải `from agent.detect import detect_crash`.
Nếu agent và evaluate chấm khác nhau -> số liệu vô nghĩa.
"""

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

# (Tùy chọn) các WARNING vô hại cần loại trừ — điền ở giai đoạn sau nếu thấy nhiễu.
BENIGN_PATTERNS: list[str] = [
    # TODO: ví dụ warning khởi động không liên quan lỗ hổng
]


def detect_crash(log_text: str) -> tuple[bool, str | None]:
    """Phát hiện crash nhân trong log.

    Args:
        log_text: nội dung dmesg / serial console gộp lại.

    Returns:
        (crashed, signature): crashed=True nếu khớp CRASH_PATTERNS (và không bị
        BENIGN_PATTERNS loại); signature là chuỗi/mẫu khớp đầu tiên, hoặc None.

    TODO Stage 4:
        - duyệt CRASH_PATTERNS bằng re.search (đa dòng).
        - loại trường hợp chỉ khớp BENIGN_PATTERNS.
        - trả signature để ghi vào result.json (crash_signature).
    """
    raise NotImplementedError("TODO Stage 4: implement detect_crash()")
