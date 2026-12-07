"""evaluate — chấm crash trên results/, dùng CÙNG MỘT detect_crash với agent.

QUAN TRỌNG: import từ agent.detect, KHÔNG viết lại logic phát hiện crash.
Nếu agent và evaluate chấm khác nhau -> số liệu vô nghĩa.

Chấm ĐỘC LẬP: đọc results/<bug_id>/console.log (kernel log do loop.py ghi) rồi
chạy detect_crash, so với result.json của agent. Lệch -> đánh dấu để soi lại.

CLI:
    python -m experiments.evaluate --results results/
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from agent.detect import detect_crash  # HÀM DÙNG CHUNG


def _load_result(bug_dir: Path) -> dict | None:
    rj = bug_dir / "result.json"
    if not rj.is_file():
        return None
    try:
        return json.loads(rj.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def evaluate_all(results_dir: str = "results") -> dict:
    """Quét results/<bug_id>/, chấm reproduced độc lập theo console.log + detect_crash.

    Returns:
        summary dict: total, agent_reproduced, eval_crashed, mismatches[], per_bug[].
    """
    root = Path(results_dir)
    per_bug: list[dict] = []
    mismatches: list[dict] = []
    total = 0
    agent_reproduced = 0
    eval_crashed = 0

    if not root.is_dir():
        return {"total": 0, "agent_reproduced": 0, "eval_crashed": 0,
                "mismatches": [], "per_bug": [], "note": f"Không thấy {results_dir}/"}

    for bug_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        result = _load_result(bug_dir)
        if result is None:
            continue
        total += 1
        bug_id = result.get("bug_id", bug_dir.name)

        agent_repro = bool(result.get("reproduced", False))
        if agent_repro:
            agent_reproduced += 1

        console_log = ""
        clog = bug_dir / "console.log"
        if clog.is_file():
            console_log = clog.read_text(encoding="utf-8", errors="replace")

        crashed, signature = detect_crash(console_log)
        if crashed:
            eval_crashed += 1

        entry = {
            "bug_id": bug_id,
            "agent_status": result.get("status"),
            "agent_reproduced": agent_repro,
            "eval_crashed": crashed,
            "eval_signature": signature,
            "has_console_log": clog.is_file(),
        }
        per_bug.append(entry)

        # Lệch: agent nói reproduced nhưng log không có crash -> NGHI NGỜ (có thể gian lận GDB
        # đã bị loại, hoặc crash không vào kernel log). Hoặc ngược lại.
        if agent_repro != crashed:
            mismatches.append(entry)

    summary = {
        "total": total,
        "agent_reproduced": agent_reproduced,
        "eval_crashed": eval_crashed,
        "mismatches": mismatches,
        "per_bug": per_bug,
    }
    return summary


def _print_summary(s: dict) -> None:
    print(f"[eval] tổng result.json: {s['total']}")
    print(f"[eval] agent báo reproduced: {s['agent_reproduced']}")
    print(f"[eval] chấm lại từ console.log (detect_crash): {s['eval_crashed']}")
    if s.get("note"):
        print(f"[eval] {s['note']}")
    if s["mismatches"]:
        print(f"[eval] ⚠ LỆCH ({len(s['mismatches'])}): agent vs chấm-lại không khớp:")
        for m in s["mismatches"]:
            print(f"       - {m['bug_id']}: agent_reproduced={m['agent_reproduced']} "
                  f"eval_crashed={m['eval_crashed']} console_log={m['has_console_log']}")
    else:
        print("[eval] OK — không có ca lệch giữa agent và chấm-lại.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="K-REPRO — chấm crash độc lập trên results/.")
    ap.add_argument("--results", default="results")
    args = ap.parse_args(argv)
    _print_summary(evaluate_all(args.results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
