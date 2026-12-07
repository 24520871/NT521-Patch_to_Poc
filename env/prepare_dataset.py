"""prepare_dataset.py — chuẩn hóa dataset/dataset.csv trước khi build/chạy.

Chạy trên HOST (WSL2), miễn phí. Chỉ dùng stdlib (csv) — không phụ thuộc thư viện ngoài.

Hợp đồng dữ liệu (BUILD_PLAN §5) — cột CỐ ĐỊNH, không đổi tên:
    bug_id, cve, commit_fix, subsystem, bug_type, has_race,
    kernel_version, source_url, kernelctf_slug, notes

`load_dataset()` và `get_commit_fix()` là giao diện mà experiments/run_experiment.py
(Stage 6) và env/build_kernel.sh dựa vào — GIỮ NGUYÊN chữ ký hàm.

CLI (tiện kiểm tra, không tốn tiền):
    python3 env/prepare_dataset.py                 # đọc ./dataset/dataset.csv
    python3 env/prepare_dataset.py path/to.csv     # đọc file khác
-> in bảng tóm tắt + validate; thoát != 0 nếu dataset hỏng.
"""
from __future__ import annotations

import csv
import sys

# Cột cố định theo đúng thứ tự brief. load_dataset() bắt header phải khớp tập này.
EXPECTED_COLUMNS: list[str] = [
    "bug_id", "cve", "commit_fix", "subsystem", "bug_type", "has_race",
    "kernel_version", "source_url", "kernelctf_slug", "notes",
]

# Chuỗi được hiểu là "true" khi chuẩn hóa cột has_race về bool.
_TRUE_STRINGS = {"1", "true", "yes", "y", "t"}

DEFAULT_DATASET = "./dataset/dataset.csv"


def _to_bool(raw: str) -> bool:
    """Chuẩn hóa giá trị has_race dạng chuỗi -> bool."""
    return raw.strip().lower() in _TRUE_STRINGS


def load_dataset(path: str = DEFAULT_DATASET,
                 force_has_race_false: bool = True) -> list[dict]:
    """Đọc dataset.csv thành list dict theo đúng cột brief.

    - Đọc bằng csv.DictReader; bỏ qua dòng trống và dòng bắt đầu bằng '#'.
    - Bắt header phải KHỚP TUYỆT ĐỐI EXPECTED_COLUMNS (sai cột -> ValueError).
    - Mỗi dòng phải có bug_id và commit_fix (rỗng -> ValueError kèm số dòng).
    - bug_id phải DUY NHẤT (trùng -> ValueError).
    - Chuẩn hóa has_race về bool. `force_has_race_false=True` (mặc định, khớp
      config.dataset.force_has_race_false) ÉP has_race=False cho MỌI dòng -> loại race.
    - Cảnh báo (stderr) nếu bug_type không chứa 'oob' (ưu tiên OOB, không chặn).

    Trả: list[dict] — mỗi bug 1 dict khóa theo EXPECTED_COLUMNS, has_race là bool.
    """
    with open(path, newline="", encoding="utf-8") as fh:
        # Lọc dòng trống / comment TRƯỚC khi đưa vào DictReader để không lệch cột.
        lines = [ln for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]
        if not lines:
            raise ValueError(f"{path}: file rỗng (không có cả header)")

        reader = csv.DictReader(lines)
        header = reader.fieldnames or []
        if header != EXPECTED_COLUMNS:
            raise ValueError(
                f"{path}: header sai.\n  mong đợi: {EXPECTED_COLUMNS}\n  thấy:     {header}"
            )

        bugs: list[dict] = []
        seen: set[str] = set()
        # enumerate từ 2: dòng 1 là header (sau khi đã lọc trống/comment).
        for n, row in enumerate(reader, start=2):
            bug_id = (row.get("bug_id") or "").strip()
            commit_fix = (row.get("commit_fix") or "").strip()
            if not bug_id:
                raise ValueError(f"{path}: dòng {n} thiếu bug_id")
            if not commit_fix:
                raise ValueError(f"{path}: dòng {n} (bug_id={bug_id}) thiếu commit_fix")
            if bug_id in seen:
                raise ValueError(f"{path}: bug_id trùng lặp: {bug_id!r}")
            seen.add(bug_id)

            # strip mọi trường cho gọn; has_race -> bool (ép False nếu cấu hình yêu cầu).
            bug = {col: (row.get(col) or "").strip() for col in EXPECTED_COLUMNS}
            bug["has_race"] = False if force_has_race_false else _to_bool(bug["has_race"])

            if "oob" not in bug["bug_type"].lower():
                print(
                    f"[prepare_dataset] CẢNH BÁO: bug_id={bug_id} có bug_type="
                    f"{bug['bug_type']!r} (ưu tiên OOB non-race)",
                    file=sys.stderr,
                )
            bugs.append(bug)

    return bugs


def get_commit_fix(bug_id: str, dataset: list[dict]) -> str:
    """Tra commit_fix của một bug_id (dùng cho build_kernel.sh / show_patch).

    Raise KeyError nếu không có bug_id trong dataset.
    """
    for bug in dataset:
        if bug["bug_id"] == bug_id:
            return bug["commit_fix"]
    raise KeyError(f"không tìm thấy bug_id={bug_id!r} trong dataset")


def _summary(bugs: list[dict]) -> None:
    """In bảng tóm tắt ngắn cho CLI."""
    print(f"  tổng số bug: {len(bugs)}")
    if not bugs:
        print("  (dataset mới chỉ có header — điền lỗi OOB ở Stage 7)")
        return
    width = max(len(b["bug_id"]) for b in bugs)
    for b in bugs:
        race = "race" if b["has_race"] else "no-race"
        print(f"  - {b['bug_id']:<{width}}  {b['bug_type']:<12} {race:<8} {b['commit_fix'][:12]}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    # --pairs: in 'bug_id<TAB>commit_fix' mỗi dòng (cho vòng lặp 'make env'); im lặng phần khác.
    pairs = "--pairs" in argv
    positional = [a for a in argv if not a.startswith("-")]
    path = positional[0] if positional else DEFAULT_DATASET
    if not pairs:
        print(f"[prepare_dataset] đọc {path}")
    try:
        bugs = load_dataset(path)
    except FileNotFoundError:
        print(f"  LỖI: không thấy file {path}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"  LỖI dataset: {exc}", file=sys.stderr)
        return 1
    if pairs:
        for b in bugs:
            print(f"{b['bug_id']}\t{b['commit_fix']}")
        return 0
    _summary(bugs)
    print("[prepare_dataset] OK — dataset hợp lệ (has_race đã ép False)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
