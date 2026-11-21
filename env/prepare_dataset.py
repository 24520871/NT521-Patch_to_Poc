"""prepare_dataset.py — chuẩn hóa dataset/dataset.csv trước khi build/chạy.

Chạy trên HOST (WSL2), miễn phí.
"""


def load_dataset(path: str) -> list[dict]:
    """Đọc dataset.csv thành list dict theo đúng cột brief.

    Cột cố định: bug_id, cve, commit_fix, subsystem, bug_type, has_race,
                 kernel_version, source_url, kernelctf_slug, notes

    TODO Stage 5:
        - đọc bằng csv.DictReader.
        - ÉP has_race=false cho mọi dòng (config.dataset.force_has_race_false) -> loại race.
        - (tùy chọn) cảnh báo nếu bug_type không phải OOB (ưu tiên OOB).
        - trả list bug dict cho run_experiment.
    """
    raise NotImplementedError("TODO Stage 5")


def get_commit_fix(bug_id: str, dataset: list[dict]) -> str:
    """Tra commit_fix của một bug_id (dùng cho build_kernel.sh / show_patch). TODO Stage 5."""
    raise NotImplementedError("TODO Stage 5")
