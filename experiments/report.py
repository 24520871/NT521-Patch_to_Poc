"""report — tổng hợp kết quả toàn dataset thành report.md.

Số liệu cốt lõi (brief): tỷ lệ reproduce, chi phí (USD), thời gian, số bước.

CLI:
    python -m experiments.report --results results/ --out report.md
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path
from typing import Any

# Số liệu SyzDirect trích TỪ BÀI BÁO K-REPRO (Table 9) — KHÔNG tự chạy SyzDirect.
# CAVEAT: SyzDirect chạy trên tập Syzbot của họ, KHÁC tập OOB/KernelCTF của ta -> chỉ so BẬC ĐỘ LỚN
# (LLM tính bằng phút vs fuzzing tính bằng giờ), không phải apples-to-apples.
SYZDIRECT_REF = {
    "source": "K-REPRO paper (arXiv 2602.07287v2), Table 9",
    "success_rate": "42/100 (42.0%)",
    "avg_time_success_min": 11.74 * 60,   # 11.74 giờ
    "avg_time_overall_min": 18.85 * 60,   # 18.85 giờ (fail = timeout 24h)
}

# Phân loại tool theo 4 nhóm (RQ1.2) — GIỮ ĐỒNG BỘ với agent/tools/__init__.py.
# gdb liệt kê sẵn tên Stage 8 để khi bật lên là tự phân loại đúng.
TOOL_CATEGORIES: dict[str, set[str]] = {
    "code_browse": {"show_patch", "read_file", "grep_code", "find_symbol", "find_refs"},
    "vm_manage": {"start_vm", "reset_vm", "stop_vm", "compile_and_upload"},
    "console": {"run_cmd", "read_dmesg", "send_signal"},
    "gdb": {"set_breakpoint", "continue_run", "read_var", "read_mem", "backtrace"},
}
_TOOL_TO_CAT: dict[str, str] = {
    name: cat for cat, names in TOOL_CATEGORIES.items() for name in names
}


# --------------------------------------------------------------------------- #
# Thống kê nhẹ                                                                #
# --------------------------------------------------------------------------- #
def wilson_ci(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Khoảng tin cậy Wilson 95% cho tỷ lệ thành công (ổn định với n nhỏ). Trả (low, high)."""
    if n <= 0:
        return (0.0, 0.0)
    p = successes / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    margin = (z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / denom
    return (max(0.0, center - margin), min(1.0, center + margin))


def _pctl(xs: list[float], q: float) -> float:
    """Phân vị tuyến tính (q trong [0,1]) — không cần numpy."""
    if not xs:
        return 0.0
    s = sorted(xs)
    if len(s) == 1:
        return float(s[0])
    k = (len(s) - 1) * q
    f = int(math.floor(k))
    c = min(f + 1, len(s) - 1)
    return float(s[f] + (s[c] - s[f]) * (k - f))


def _dist(xs: list[float]) -> dict[str, float]:
    if not xs:
        return {"mean": 0.0, "median": 0.0, "min": 0.0, "max": 0.0, "p90": 0.0}
    return {
        "mean": statistics.fmean(xs),
        "median": statistics.median(xs),
        "min": min(xs),
        "max": max(xs),
        "p90": _pctl(xs, 0.90),
    }


# --------------------------------------------------------------------------- #
# Thu thập dữ liệu                                                            #
# --------------------------------------------------------------------------- #
def _collect_results(results_dir: str, only_bugs: set[str] | None = None) -> list[dict]:
    root = Path(results_dir)
    out: list[dict] = []
    if not root.is_dir():
        return out
    for bug_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        if only_bugs is not None and bug_dir.name not in only_bugs:
            continue
        rj = bug_dir / "result.json"
        if not rj.is_file():
            continue
        try:
            out.append(json.loads(rj.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return out


def _load_subsystems(dataset_path: str) -> dict[str, str]:
    """Map bug_id -> subsystem (result.json không giữ subsystem; join từ dataset nếu có)."""
    p = Path(dataset_path)
    mapping: dict[str, str] = {}
    if not p.is_file():
        return mapping
    try:
        with p.open("r", encoding="utf-8", newline="") as f:
            lines = [ln for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
        for row in csv.DictReader(lines):
            bid = (row.get("bug_id") or "").strip()
            if bid:
                mapping[bid] = (row.get("subsystem") or "").strip()
    except (OSError, csv.Error):
        pass
    return mapping


def _collect_tool_usage(results_dir: str, only_bugs: set[str] | None = None) -> dict[str, Any]:
    """Đếm lượt agent CHỦ ĐỘNG gọi tool (role=tool_call) trong run.jsonl mỗi lỗi.

    read_dmesg/start_vm tự động mỗi bước được ghi role=tool_result -> KHÔNG tính.
    Trả: {"per_bug": [{cat:count,.., "_total":n}], "tool_counter": {name:n}, "n_runs": int}.
    """
    root = Path(results_dir)
    per_bug: list[dict[str, int]] = []
    tool_counter: dict[str, int] = {}
    if not root.is_dir():
        return {"per_bug": per_bug, "tool_counter": tool_counter, "n_runs": 0}

    for bug_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        if only_bugs is not None and bug_dir.name not in only_bugs:
            continue
        rl = bug_dir / "run.jsonl"
        if not rl.is_file():
            continue
        cats: dict[str, int] = {c: 0 for c in TOOL_CATEGORIES}
        cats["other"] = 0
        total = 0
        try:
            lines = rl.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("role") != "tool_call":
                continue
            name = rec.get("tool_name")
            if not name:
                continue
            total += 1
            cat = _TOOL_TO_CAT.get(name, "other")
            cats[cat] += 1
            tool_counter[name] = tool_counter.get(name, 0) + 1
        cats["_total"] = total
        per_bug.append(cats)

    return {"per_bug": per_bug, "tool_counter": tool_counter, "n_runs": len(per_bug)}


def tool_usage_section(usage: dict[str, Any]) -> str:
    """Dựng section Tool usage (RQ1.2): tổng/TB mỗi nhóm + chi tiết từng tool."""
    per_bug: list[dict[str, int]] = usage["per_bug"]
    n = usage["n_runs"]
    if not n:
        return ""
    cats = list(TOOL_CATEGORIES) + ["other"]
    totals = {c: sum(b.get(c, 0) for b in per_bug) for c in cats}
    grand = sum(b.get("_total", 0) for b in per_bug)

    lines = [
        "## Tool usage (RQ1.2)",
        "",
        f"- **Tổng lượt gọi tool (agent chủ động):** {grand} qua {n} ca "
        f"| TB **{grand / n:.1f}** lượt/ca",
        "",
        "| Nhóm tool | tổng lượt | TB/ca | % |",
        "|---|---|---|---|",
    ]
    for c in cats:
        if totals[c] == 0 and c == "other":
            continue
        pct = (totals[c] / grand * 100) if grand else 0.0
        lines.append(f"| {c} | {totals[c]} | {totals[c] / n:.1f} | {pct:.0f}% |")

    lines += ["", "**Chi tiết theo từng tool:**", "",
              "| tool | nhóm | tổng lượt | TB/ca |", "|---|---|---|---|"]
    for name, cnt in sorted(usage["tool_counter"].items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"| {name} | {_TOOL_TO_CAT.get(name, 'other')} | {cnt} | {cnt / n:.1f} |")

    lines += [
        "",
        "> Ghi chú: chỉ đếm bản ghi `role=tool_call` (agent chủ động gọi). "
        "`read_dmesg`/`start_vm` chạy tự động mỗi bước (role=tool_result) KHÔNG tính.",
        "",
    ]
    return "\n".join(lines)


def _our_stats(results: list[dict]) -> dict[str, Any]:
    n = len(results)
    repro = [r for r in results if r.get("reproduced")]
    durations_min = [float(r.get("duration_sec", 0.0) or 0.0) / 60.0 for r in results]
    repro_durations_min = [float(r.get("duration_sec", 0.0) or 0.0) / 60.0 for r in repro]
    costs = [float(r.get("cost_usd", 0.0) or 0.0) for r in results]
    return {
        "n": n,
        "reproduced": len(repro),
        "success_rate": (len(repro) / n) if n else 0.0,
        "avg_time_success_min": statistics.fmean(repro_durations_min) if repro_durations_min else 0.0,
        "avg_time_overall_min": statistics.fmean(durations_min) if durations_min else 0.0,
        "avg_cost_usd": statistics.fmean(costs) if costs else 0.0,
        "total_cost_usd": sum(costs),
    }


# --------------------------------------------------------------------------- #
# So sánh SyzDirect                                                           #
# --------------------------------------------------------------------------- #
def compare_to_syzdirect(our_stats: dict) -> str:
    """Bảng so sánh thời gian/tỷ lệ TB của ta vs SYZDIRECT_REF (KÈM caveat khác tập dữ liệu)."""
    ours_rate = f"{our_stats['reproduced']}/{our_stats['n']} ({our_stats['success_rate']:.1%})"
    lines = [
        "## So sánh với SyzDirect (chỉ bậc độ lớn)",
        "",
        f"> ⚠ **Caveat:** SyzDirect chạy trên tập Syzbot của họ, KHÁC tập OOB/KernelCTF của ta. "
        f"Nguồn: {SYZDIRECT_REF['source']}. Chỉ so **bậc độ lớn** (LLM tính bằng **phút** vs "
        f"fuzzing tính bằng **giờ**), KHÔNG phải apples-to-apples.",
        "",
        "| Hệ thống | Tỷ lệ thành công | TG trung bình (ca thành công) | TG trung bình (toàn bộ) |",
        "|---|---|---|---|",
        f"| **K-REPRO (ta)** | {ours_rate} | {our_stats['avg_time_success_min']:.1f} phút "
        f"| {our_stats['avg_time_overall_min']:.1f} phút |",
        f"| SyzDirect (bài báo) | {SYZDIRECT_REF['success_rate']} "
        f"| {SYZDIRECT_REF['avg_time_success_min']:.0f} phút ({SYZDIRECT_REF['avg_time_success_min']/60:.2f} h) "
        f"| {SYZDIRECT_REF['avg_time_overall_min']:.0f} phút ({SYZDIRECT_REF['avg_time_overall_min']/60:.2f} h) |",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Dựng report.md                                                             #
# --------------------------------------------------------------------------- #
def build_report(results_dir: str = "results", out: str = "report.md",
                 dataset_path: str = "dataset/dataset.csv",
                 only_bugs: set[str] | None = None,
                 title: str = "# K-REPRO — Report") -> str:
    """Sinh report từ result.json trong results_dir. Trả đường dẫn file đã ghi.

    only_bugs: nếu đặt, chỉ gộp các bug_id trong tập này (dùng cho report TỪNG LẦN CHẠY).
               None = gộp tất cả bug (report tổng).
    title: tiêu đề H1 của report.
    """
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    results = _collect_results(results_dir, only_bugs)
    stats = _our_stats(results)
    subsys = _load_subsystems(dataset_path)

    md: list[str] = [title, ""]

    if not results:
        md.append(f"_Chưa có result.json nào trong `{results_dir}/`. Chạy `make run` trước._")
        text = "\n".join(md) + "\n"
        Path(out).write_text(text, encoding="utf-8")
        return out

    n = stats["n"]
    low, high = wilson_ci(stats["reproduced"], n)

    # --- Tổng quan ---
    md += [
        "## Tổng quan",
        "",
        f"- **Tỷ lệ reproduce:** {stats['reproduced']}/{n} = **{stats['success_rate']:.1%}** "
        f"(Wilson 95% CI: {low:.1%} – {high:.1%})",
        f"- **Tổng chi phí:** ${stats['total_cost_usd']:.4f} | TB ${stats['avg_cost_usd']:.4f}/lỗi",
        f"- **Thời gian TB (toàn bộ):** {stats['avg_time_overall_min']:.1f} phút "
        f"| (ca thành công) {stats['avg_time_success_min']:.1f} phút",
        "",
    ]

    # --- Phân bố ---
    costs = [float(r.get("cost_usd", 0.0) or 0.0) for r in results]
    durs = [float(r.get("duration_sec", 0.0) or 0.0) / 60.0 for r in results]
    steps = [int(r.get("steps", 0) or 0) for r in results]
    poc_iters = [int(r.get("poc_iterations") or 0) for r in results]
    one_shot = sum(1 for r in results if r.get("reproduced") and (r.get("poc_iterations") or 0) == 1)

    def _row(label: str, d: dict[str, float], fmt: str) -> str:
        return (f"| {label} | {d['mean']:{fmt}} | {d['median']:{fmt}} | {d['min']:{fmt}} "
                f"| {d['max']:{fmt}} | {d['p90']:{fmt}} |")

    md += [
        "## Phân bố (mean / median / min / max / p90)",
        "",
        "| Chỉ số | mean | median | min | max | p90 |",
        "|---|---|---|---|---|---|",
        _row("cost_usd", _dist(costs), ".4f"),
        _row("duration (phút)", _dist(durs), ".1f"),
        _row("steps", _dist([float(x) for x in steps]), ".1f"),
        _row("poc_iterations", _dist([float(x) for x in poc_iters]), ".1f"),
        "",
        f"- **One-shot** (reproduce ngay lần compile+upload đầu): {one_shot}/{stats['reproduced']} ca thành công",
        "",
    ]

    # --- Bảng per-bug ---
    md += [
        "## Chi tiết từng lỗi",
        "",
        "| bug_id | status | repro | steps | poc_iters | cost ($) | TG (phút) | crash_signature |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        sig = (r.get("crash_signature") or "")
        sig = (sig[:48] + "…") if len(sig) > 49 else sig
        md.append(
            f"| {r.get('bug_id','')} | {r.get('status','')} | "
            f"{'✅' if r.get('reproduced') else '—'} | {r.get('steps',0)} | "
            f"{r.get('poc_iterations') or 0} | {float(r.get('cost_usd',0.0)):.4f} | "
            f"{float(r.get('duration_sec',0.0))/60:.1f} | {sig} |"
        )
    md.append("")

    # --- Breakdown theo subsystem (nếu join được dataset) ---
    if subsys:
        by_sub: dict[str, list[dict]] = {}
        for r in results:
            s = subsys.get(r.get("bug_id", ""), "?") or "?"
            by_sub.setdefault(s, []).append(r)
        md += ["## Theo subsystem", "", "| subsystem | reproduce | tổng |", "|---|---|---|"]
        for s in sorted(by_sub):
            rs = by_sub[s]
            md.append(f"| {s} | {sum(1 for r in rs if r.get('reproduced'))} | {len(rs)} |")
        md.append("")

    # --- Tool usage (RQ1.2) ---
    usage = _collect_tool_usage(results_dir, only_bugs)
    section = tool_usage_section(usage)
    if section:
        md.append(section)

    # --- So sánh SyzDirect ---
    md.append(compare_to_syzdirect(stats))

    text = "\n".join(md) + "\n"
    Path(out).write_text(text, encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="K-REPRO — tổng hợp report.md từ results/.")
    ap.add_argument("--results", default="results")
    ap.add_argument("--out", default="report.md")
    ap.add_argument("--dataset", default="dataset/dataset.csv")
    args = ap.parse_args(argv)
    path = build_report(args.results, args.out, args.dataset)
    print(f"[report] đã ghi {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
