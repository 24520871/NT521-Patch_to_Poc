"""run_experiment — chạy agent trên toàn dataset, TUẦN TỰ 1 VM/lần. Cộng dồn chi phí toàn cục.

(Mảng 3 gọi Mảng 2.) Đây là chỗ gọi agent.loop.run_one cho từng lỗi.

CLI:
    python -m experiments.run_experiment --config config/config.yaml
    python -m experiments.run_experiment --limit 2      # pilot 2 lỗi đầu để đo chi phí
"""

from __future__ import annotations

import argparse
import copy
import os
import sys
from pathlib import Path
from typing import Any

import yaml

from env.prepare_dataset import load_dataset


def _load_config(config_path: str) -> dict[str, Any]:
    p = Path(config_path)
    if not p.is_file():
        raise FileNotFoundError(
            f"Không thấy config tại {config_path}. "
            f"Copy config/config.example.yaml -> config/config.yaml rồi sửa paths.*"
        )
    with p.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{config_path}: nội dung không phải mapping YAML")
    return data


def main(config_path: str = "config/config.yaml", limit: int | None = None) -> int:
    """Điểm vào `make run`. Trả 0 nếu chạy xong (kể cả có lỗi per-bug), != 0 nếu lỗi cấu hình."""
    # import muộn: agent.loop kéo theo pexpect (POSIX) — chỉ cần khi THỰC SỰ chạy.
    from agent.loop import run_one

    try:
        config = _load_config(config_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[run] LỖI config: {exc}", file=sys.stderr)
        return 1

    if not os.environ.get("DEEPSEEK_API_KEY"):
        print("[run] CẢNH BÁO: chưa set DEEPSEEK_API_KEY — mọi lỗi sẽ fail khi gọi API.",
              file=sys.stderr)

    paths_cfg = config.get("paths", {})
    budget_cfg = config.get("budget", {})
    ds_cfg = config.get("dataset", {})

    dataset_path = paths_cfg.get("dataset", "./dataset/dataset.csv")
    force_no_race = bool(ds_cfg.get("force_has_race_false", True))

    try:
        bugs = load_dataset(dataset_path, force_has_race_false=force_no_race)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[run] LỖI dataset: {exc}", file=sys.stderr)
        return 1

    if limit is not None and limit > 0:
        bugs = bugs[:limit]

    if not bugs:
        print("[run] Dataset rỗng (chưa điền lỗi). Không có gì để chạy.")
        return 0

    usd_total = float(budget_cfg.get("usd_total", 20.0))
    usd_per_bug = float(budget_cfg.get("usd_per_bug", 1.0))
    warn_fraction = float(budget_cfg.get("warn_at_fraction", 0.7))

    spent = 0.0
    warned = False
    results: list[dict] = []

    print(f"[run] {len(bugs)} lỗi | trần toàn cục ${usd_total:.2f} | trần/lỗi ${usd_per_bug:.2f}")

    for i, bug in enumerate(bugs, start=1):
        bug_id = bug.get("bug_id", f"bug_{i}")

        # Dừng sạch nếu đã chạm trần toàn cục TRƯỚC khi tốn thêm tiền.
        if spent >= usd_total:
            print(f"[run] ĐÃ CHẠM trần toàn cục ${usd_total:.2f} (đã tiêu ${spent:.4f}). "
                  f"Bỏ qua {len(bugs) - i + 1} lỗi còn lại.")
            break

        # Trần cho lỗi này = min(trần/lỗi, phần ngân sách còn lại) để không vượt usd_total.
        remaining = usd_total - spent
        per_bug_cap = min(usd_per_bug, remaining)
        bug_config = copy.deepcopy(config)
        bug_config.setdefault("budget", {})["usd_per_bug"] = per_bug_cap

        print(f"[run] ({i}/{len(bugs)}) {bug_id} — cap ${per_bug_cap:.4f}, đã tiêu ${spent:.4f}")

        try:
            result = run_one(bug, bug_config)
        except Exception as exc:  # noqa: BLE001 — 1 lỗi hỏng không được giết cả run
            print(f"[run]   ! {bug_id} ném ngoại lệ: {type(exc).__name__}: {exc}", file=sys.stderr)
            result = {
                "bug_id": bug_id, "status": "error", "reproduced": False,
                "steps": 0, "cost_usd": 0.0, "duration_sec": 0.0,
                "error": f"{type(exc).__name__}: {exc}",
            }

        results.append(result)
        spent += float(result.get("cost_usd", 0.0) or 0.0)

        print(f"[run]   -> status={result.get('status')} reproduced={result.get('reproduced')} "
              f"steps={result.get('steps')} cost=${float(result.get('cost_usd', 0.0)):.4f} "
              f"| tổng ${spent:.4f}")

        if not warned and usd_total > 0 and spent >= warn_fraction * usd_total:
            warned = True
            print(f"[run] *** CẢNH BÁO NGÂN SÁCH: đã dùng ${spent:.4f} "
                  f"(>= {warn_fraction:.0%} của ${usd_total:.2f}) ***")

    repro = sum(1 for r in results if r.get("reproduced"))
    print(f"\n[run] XONG: {repro}/{len(results)} reproduced | tổng chi phí ${spent:.4f}")
    print(f"[run] Chi tiết ở {paths_cfg.get('results_dir', './results')}/<bug_id>/result.json. "
          f"Chạy `make report` để tổng hợp.")
    return 0


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="K-REPRO — chạy agent toàn dataset (tuần tự).")
    ap.add_argument("--config", default="config/config.yaml")
    ap.add_argument("--limit", type=int, default=None,
                    help="Chỉ chạy N lỗi đầu (pilot đo chi phí).")
    return ap.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    raise SystemExit(main(config_path=args.config, limit=args.limit))
