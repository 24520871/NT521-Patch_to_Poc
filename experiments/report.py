"""report — tổng hợp kết quả toàn dataset thành report.md.

Số liệu cốt lõi (brief): tỷ lệ reproduce, chi phí (USD), thời gian, số bước.
"""


def build_report(results_dir: str = "results", out: str = "report.md") -> None:
    """Sinh report.md.

    TODO Stage 6:
        - gom mọi result.json trong results_dir.
        - tính: reproduced / tổng; tổng & trung bình cost_usd; thời gian; số bước TB.
        - bảng per-bug + dòng tổng.
        - (Stage 8) nếu có ablation: thêm bảng so sánh có/không GDB.
    """
    raise NotImplementedError("TODO Stage 6")


if __name__ == "__main__":
    build_report()
