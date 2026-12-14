"""run_experiment — chạy agent trên toàn dataset, TUẦN TỰ 1 VM/lần. Cộng dồn chi phí toàn cục.

(Mảng 3 gọi Mảng 2.) Đây là chỗ gọi agent.loop.run_one cho từng lỗi.

CLI:
    python -m experiments.run_experiment --config config/config.yaml
    python -m experiments.run_experiment --limit 2      # pilot 2 lỗi đầu để đo chi phí
"""

from __future__ import annotations

import argparse
import copy
import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any

import yaml

from env.prepare_dataset import load_dataset

# Trạng thái coi là "đã chạy xong hợp lệ" -> lần chạy sau BỎ QUA (không chạy trùng).
# error/boot_failed là hỏng hạ tầng (mạng, boot...) -> KHÔNG tính là xong, sẽ chạy lại.
_DONE_STATUSES = {"reproduced", "not_reproduced", "budget_exceeded", "timeout"}


def _existing_status(results_dir: str, bug_id: str) -> str | None:
    """Đọc status của result.json đã có (nếu có) để quyết định skip."""
    rj = Path(results_dir) / bug_id / "result.json"
    if not rj.is_file():
        return None
    try:
        return json.loads(rj.read_text(encoding="utf-8")).get("status")
    except (OSError, json.JSONDecodeError):
        return None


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


def _load_dotenv(path: str = ".env") -> None:
    """Nạp biến từ .env vào os.environ nếu CHƯA có sẵn trong môi trường.

    Chỉ stdlib. Bỏ qua khi không có file. Mỗi dòng KEY=VALUE (cho phép tiền tố
    'export '); bỏ dòng trống và dòng '#'. Strip khoảng trắng, \\r (CRLF kiểu
    Windows) và cặp nháy bao ngoài. KHÔNG ghi đè biến đã export sẵn — môi trường
    thật luôn thắng .env (vd DEEPSEEK_API_KEY=... trong .env ở gốc repo).
    """
    p = Path(path)
    if not p.is_file():
        return
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError:
        return
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        if s.startswith("export "):
            s = s[len("export "):]
        key, _, val = s.partition("=")
        key = key.strip()
        val = val.strip().strip("\r")
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key and key not in os.environ:
            os.environ[key] = val


def main(config_path: str = "config/config.yaml", limit: int | None = None,
         force: bool = False, only: list[str] | None = None) -> int:
    """Điểm vào `make run`. Trả 0 nếu chạy xong (kể cả có lỗi per-bug), != 0 nếu lỗi cấu hình.

    force=True: chạy lại cả bug đã có kết quả hợp lệ (mặc định BỎ QUA chúng).
    """
    # import muộn: agent.loop kéo theo pexpect (POSIX) — chỉ cần khi THỰC SỰ chạy.
    from agent.loop import run_one

    try:
        config = _load_config(config_path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[run] LỖI config: {exc}", file=sys.stderr)
        return 1

    _load_dotenv()  # nạp .env nếu có (biến đã export sẵn trong shell vẫn được giữ)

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

    # Lọc theo --bug: chạy RIÊNG 1 vài lỗi cho nhanh, khỏi đợi cả dataset tuần tự.
    if only:
        want = {b.strip() for item in only for b in item.split(",") if b.strip()}
        all_ids = [bug.get("bug_id") for bug in bugs]
        missing = want - set(all_ids)
        if missing:
            print(f"[run] LỖI --bug: không thấy bug_id: {', '.join(sorted(missing))}. "
                  f"Có trong dataset: {', '.join(x for x in all_ids if x)}", file=sys.stderr)
            return 1
        bugs = [bug for bug in bugs if bug.get("bug_id") in want]

    if limit is not None and limit > 0 and not only:
        bugs = bugs[:limit]

    if not bugs:
        print("[run] Dataset rỗng (chưa điền lỗi). Không có gì để chạy.")
        return 0

    usd_total = float(budget_cfg.get("usd_total", 20.0))
    usd_per_bug = float(budget_cfg.get("usd_per_bug", 1.0))
    warn_fraction = float(budget_cfg.get("warn_at_fraction", 0.7))

    results_dir = paths_cfg.get("results_dir", "./results")
    run_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

    spent = 0.0
    warned = False
    results: list[dict] = []
    ran_bug_ids: list[str] = []   # các bug THỰC SỰ chạy lần này (bỏ qua không tính)

    print(f"[run] {len(bugs)} lỗi | trần toàn cục ${usd_total:.2f} | trần/lỗi ${usd_per_bug:.2f}")

    for i, bug in enumerate(bugs, start=1):
        bug_id = bug.get("bug_id", f"bug_{i}")

        # Chống chạy TRÙNG: bug đã có kết quả hợp lệ -> bỏ qua (trừ khi force).
        if not force:
            prev = _existing_status(results_dir, bug_id)
            if prev in _DONE_STATUSES:
                print(f"[run] ({i}/{len(bugs)}) {bug_id} — BỎ QUA (đã có kết quả "
                      f"'{prev}'). Xoá results/{bug_id}/ hoặc dùng FORCE=1 để chạy lại.")
                continue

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
        ran_bug_ids.append(bug_id)
        spent += float(result.get("cost_usd", 0.0) or 0.0)

        print(f"[run]   -> status={result.get('status')} reproduced={result.get('reproduced')} "
              f"steps={result.get('steps')} cost=${float(result.get('cost_usd', 0.0)):.4f} "
              f"| tổng ${spent:.4f}")

        if not warned and usd_total > 0 and spent >= warn_fraction * usd_total:
            warned = True
            print(f"[run] *** CẢNH BÁO NGÂN SÁCH: đã dùng ${spent:.4f} "
                  f"(>= {warn_fraction:.0%} của ${usd_total:.2f}) ***")

    repro = sum(1 for r in results if r.get("reproduced"))
    print(f"\n[run] XONG: {repro}/{len(results)} reproduced lần này | tổng chi phí ${spent:.4f}")

    # Report RIÊNG cho lần chạy này (chỉ các bug vừa chạy), không ghi đè lần trước.
    if ran_bug_ids:
        try:
            from experiments.report import build_report
            reports_dir = Path("reports")
            reports_dir.mkdir(parents=True, exist_ok=True)
            run_report = str(reports_dir / f"run_{run_id}.md")
            build_report(results_dir, out=run_report, dataset_path=dataset_path,
                         only_bugs=set(ran_bug_ids),
                         title=f"# K-REPRO — Run {run_id}")
            print(f"[run] Report lần chạy: {run_report}")
        except Exception as exc:  # noqa: BLE001 — report lỗi không được giết run
            print(f"[run] (không dựng được report lần chạy: {exc})", file=sys.stderr)
    else:
        print("[run] (không có bug nào chạy lần này — tất cả đã có kết quả. "
              "Dùng FORCE=1 để chạy lại.)")

    print(f"[run] Chi tiết ở {results_dir}/<bug_id>/result.json. "
          f"Chạy `make report` để dựng report TỔNG (mọi bug).")
    return 0


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="K-REPRO — chạy agent toàn dataset (tuần tự).")
    ap.add_argument("--config", default="config/config.yaml")
    ap.add_argument("--limit", type=int, default=None,
                    help="Chỉ chạy N lỗi đầu (pilot đo chi phí).")
    ap.add_argument("--force", action="store_true",
                    help="Chạy lại cả bug đã có kết quả hợp lệ (mặc định bỏ qua).")
    ap.add_argument("--bug", action="append", default=None, metavar="BUG_ID",
                    help="Chỉ chạy (các) bug_id này — lặp lại (--bug A --bug B) hoặc phẩy "
                         "(--bug A,B). Bỏ qua --limit khi dùng.")
    return ap.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    raise SystemExit(main(config_path=args.config, limit=args.limit, force=args.force,
                          only=args.bug))
