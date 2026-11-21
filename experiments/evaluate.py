"""evaluate — chấm crash trên results/, dùng CÙNG MỘT detect_crash với agent.

QUAN TRỌNG: import từ agent.detect, KHÔNG viết lại logic phát hiện crash.
Nếu agent và evaluate chấm khác nhau -> số liệu vô nghĩa.
"""

from agent.detect import detect_crash  # HÀM DÙNG CHUNG


def evaluate_all(results_dir: str = "results") -> dict:
    """Quét results/<bug_id>/, chấm reproduced theo console.log + detect_crash.

    TODO Stage 6:
        - với mỗi bug_id: đọc console.log, chạy detect_crash -> crashed, signature.
        - đối chiếu với result.json (status/reproduced); đánh dấu lệch nếu có.
        - chống gian lận: nếu crash gắn với thao tác GDB ghi bộ nhớ/gọi hàm -> không tính reproduced.
        - trả summary: tổng số, số reproduced, danh sách lệch.
    """
    raise NotImplementedError("TODO Stage 6")


if __name__ == "__main__":
    evaluate_all()
