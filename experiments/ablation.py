"""ablation — so sánh hiệu quả CÓ vs KHÔNG công cụ GDB (biến ablation chính của đề tài).

Chạy ở Stage 8 (cuối cùng), nếu còn thời gian.
"""


def run_ablation(results_dir: str = "results") -> dict:
    """So sánh 2 cấu hình (gdb bật/tắt) trên cùng tập lỗi.

    TODO Stage 8:
        - chạy (hoặc đọc kết quả đã chạy) 2 lần: agent.tools.gdb=False và =True.
        - so tỷ lệ reproduce / số bước / chi phí giữa hai nhóm.
        - trả bảng so sánh cho report.py.
    """
    raise NotImplementedError("TODO Stage 8")


if __name__ == "__main__":
    run_ablation()
