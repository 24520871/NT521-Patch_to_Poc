"""report — tổng hợp kết quả toàn dataset thành report.md.

Số liệu cốt lõi (brief): tỷ lệ reproduce, chi phí (USD), thời gian, số bước.
"""

# Số liệu SyzDirect trích TỪ BÀI BÁO K-REPRO (Table 9) — KHÔNG tự chạy SyzDirect.
# CAVEAT: SyzDirect chạy trên tập Syzbot của họ, KHÁC tập OOB/KernelCTF của ta -> chỉ so BẬC ĐỘ LỚN
# (LLM tính bằng phút vs fuzzing tính bằng giờ), không phải apples-to-apples.
SYZDIRECT_REF = {
    "source": "K-REPRO paper (arXiv 2602.07287v2), Table 9",
    "success_rate": "42/100 (42.0%)",
    "avg_time_success_min": 11.74 * 60,   # 11.74 giờ
    "avg_time_overall_min": 18.85 * 60,   # 18.85 giờ (fail = timeout 24h)
}


def compare_to_syzdirect(our_stats: dict) -> str:
    """Dựng bảng so sánh thời gian/tỷ lệ TB của ta vs SYZDIRECT_REF.

    TODO Stage 6/7:
        - our_stats: {success_rate, avg_time_success_min, avg_time_overall_min, avg_cost_usd}.
        - in bảng 2 dòng (Ta / SyzDirect) + GHI RÕ caveat khác tập dữ liệu.
    """
    raise NotImplementedError("TODO Stage 6/7")


def build_report(results_dir: str = "results", out: str = "report.md") -> None:
    """Sinh report.md.

    TODO Stage 6:
        - gom mọi result.json trong results_dir.
        - tính: reproduced / tổng; tổng & trung bình cost_usd; thời gian; số bước TB.
        - bảng per-bug + dòng tổng.
        - (Stage 8) nếu có ablation: thêm bảng so sánh có/không GDB.

    Thống kê nhẹ (dataset 1 nhóm, n nhỏ — chỉ dùng cái có nghĩa, TRÁNH p-value cho 1 nhóm):
        - tỷ lệ thành công + Wilson 95% CI (wilson_ci() dưới đây).
        - phân bố cost_usd / duration_sec / steps: mean, median, min, max, p90.
        - số vòng PoC trung bình, tỷ lệ one-shot (reproduced ở lần compile+upload đầu).
        - breakdown theo subsystem (như Table 10 bài báo) nếu đủ ca.
    """
    raise NotImplementedError("TODO Stage 6")


def wilson_ci(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Khoảng tin cậy Wilson 95% cho tỷ lệ thành công (ổn định với n nhỏ).

    TODO Stage 6: công thức Wilson score (không cần scipy). Trả (low, high).
    """
    raise NotImplementedError("TODO Stage 6")


if __name__ == "__main__":
    build_report()
