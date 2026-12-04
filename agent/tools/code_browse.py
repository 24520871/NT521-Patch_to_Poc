"""Nhóm code_browse (chạy trên HOST, miễn phí) — hiểu lỗi từ mã nguồn nhân.

Dùng để agent đọc diff bản vá và vùng mã liên quan trước khi viết PoC.
"""

from __future__ import annotations

import csv
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import yaml

_DEFAULT_CONFIG: dict[str, Any] = {}


def set_default_config(config: dict[str, Any]) -> None:
    """Cho phép caller truyền config đã load sẵn."""
    global _DEFAULT_CONFIG
    _DEFAULT_CONFIG = config or {}


def _get_config() -> dict[str, Any]:
    if _DEFAULT_CONFIG:
        return _DEFAULT_CONFIG
    cfg_path = Path("config/config.yaml")
    if cfg_path.is_file():
        with cfg_path.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
            if isinstance(data, dict):
                return data
    return {}


def _get_kernel_src(cfg: dict[str, Any]) -> Path:
    return Path(cfg.get("paths", {}).get("kernel_src", "./linux"))


def _get_dataset_path(cfg: dict[str, Any]) -> Path:
    return Path(cfg.get("paths", {}).get("dataset", "./dataset/dataset.csv"))


def _resolve_safe_path(base_dir: Path, rel_or_abs: str) -> Path | None:
    base_resolved = base_dir.resolve()
    target = Path(rel_or_abs)
    resolved = target.resolve() if target.is_absolute() else (base_resolved / target).resolve()
    try:
        resolved.relative_to(base_resolved)
    except ValueError:
        return None
    return resolved


def _lookup_commit_fix(bug_id: str, dataset_path: Path) -> str | None:
    """Tra commit_fix của bug_id trong dataset.csv."""
    if not dataset_path.is_file():
        return None

    target_id = bug_id.strip()
    id_cols = ("bug_id", "id", "cve_id", "syz_id", "name")
    commit_cols = ("commit_fix", "fix_commit", "commit", "patch_commit", "fix")

    with dataset_path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            return None

        id_col = next((c for c in id_cols if c in reader.fieldnames), None)
        commit_col = next((c for c in commit_cols if c in reader.fieldnames), None)
        if not id_col or not commit_col:
            return None

        for row in reader:
            if (row.get(id_col) or "").strip() == target_id:
                commit_val = (row.get(commit_col) or "").strip()
                if commit_val:
                    return commit_val
    return None


def show_patch(bug_id: str) -> str:
    """Trả diff của commit vá cho bug_id."""
    cfg = _get_config()
    kernel_src = _get_kernel_src(cfg)
    dataset_path = _get_dataset_path(cfg)

    if not kernel_src.is_dir():
        return f"ERROR: Không tìm thấy thư mục kernel_src tại {kernel_src}"

    commit_fix = _lookup_commit_fix(bug_id, dataset_path)
    if not commit_fix:
        return f"ERROR: Không tìm thấy commit_fix cho bug_id='{bug_id}' trong {dataset_path}"

    proc = subprocess.run(
        ["git", "-C", str(kernel_src), "show", commit_fix],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        return f"ERROR: git show {commit_fix} thất bại: {err}"

    diff_text = proc.stdout or ""
    if len(diff_text) > 25000:
        return diff_text[:25000] + "\n... [diff truncated at 25000 chars]"
    return diff_text


def read_file(path: str, start: int = 1, end: int | None = None) -> str:
    """Đọc mã theo khoảng dòng [start, end] để tránh tràn context."""
    cfg = _get_config()
    kernel_src = _get_kernel_src(cfg)
    if not kernel_src.is_dir():
        return f"ERROR: Không tìm thấy thư mục kernel_src tại {kernel_src}"

    target = _resolve_safe_path(kernel_src, path)
    if target is None:
        return f"ERROR: Đường dẫn ngoài kernel_src: {path}"
    if not target.is_file():
        return f"ERROR: Không tìm thấy file: {path}"
    if target.stat().st_size > 8 * 1024 * 1024:
        return f"ERROR: File quá lớn (> 8MB): {path}"

    s_line = max(1, int(start))
    try:
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return f"ERROR: Không đọc được file {path}: {exc}"

    total = len(lines)
    if total == 0:
        return f"# {path} (empty file)"
    if s_line > total:
        return f"ERROR: start ({s_line}) vượt quá tổng số dòng ({total}) của {path}"

    e_line = total if end is None else max(s_line, int(end))
    # Kẹp tối đa 300 dòng mỗi lần đọc để giữ context gọn
    if e_line - s_line + 1 > 300:
        e_line = s_line + 299
    e_line = min(e_line, total)

    rel_path = os.path.relpath(target, kernel_src.resolve())
    out = [f"# {rel_path} (lines {s_line}-{e_line} of {total})"]
    for idx in range(s_line, e_line + 1):
        out.append(f"{idx:6d} | {lines[idx - 1]}")
    return "\n".join(out)


def grep_code(pattern: str, path_glob: str = "**") -> str:
    """Tìm pattern trong mã nhân, trả danh sách 'file:line'."""
    if not pattern or not pattern.strip():
        return "ERROR: Pattern không được rỗng."

    cfg = _get_config()
    kernel_src = _get_kernel_src(cfg)
    if not kernel_src.is_dir():
        return f"ERROR: Không tìm thấy thư mục kernel_src tại {kernel_src}"

    max_matches = 60
    glob_pat = (path_glob or "**").strip()
    matches: list[str] = []

    if shutil.which("rg"):
        cmd = ["rg", "-n", "--no-heading"]
        if glob_pat and glob_pat != "**":
            cmd.extend(["--glob", glob_pat])
        cmd.extend([pattern, str(kernel_src)])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if proc.returncode not in (0, 1) and proc.stderr:
            return f"ERROR: rg lỗi: {proc.stderr.strip()}"
        raw = (proc.stdout or "").splitlines()
    elif shutil.which("git") and (kernel_src / ".git").exists():
        cmd = ["git", "-C", str(kernel_src), "grep", "-n", "-E", pattern]
        if glob_pat and glob_pat != "**":
            cmd.extend(["--", glob_pat])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        raw = (proc.stdout or "").splitlines()
    else:
        regex = re.compile(pattern)
        raw = []
        for dirpath, _, filenames in os.walk(kernel_src):
            for fn in filenames:
                fp = Path(dirpath) / fn
                rel = os.path.relpath(fp, kernel_src)
                if glob_pat != "**" and not fp.match(glob_pat) and not Path(rel).match(glob_pat):
                    continue
                try:
                    for ln, text in enumerate(fp.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                        if regex.search(text):
                            raw.append(f"{rel}:{ln}:{text}")
                except OSError:
                    continue

    src_resolved = str(kernel_src.resolve()) + "/"
    src_raw = str(kernel_src) + "/"
    for line in raw:
        item = line
        for prefix in (src_resolved, src_raw):
            if item.startswith(prefix):
                item = item[len(prefix) :]
                break
        parts = item.split(":", 2)
        if len(parts) >= 2:
            matches.append(f"{parts[0]}:{parts[1]}")
        if len(matches) >= max_matches:
            break

    if not matches:
        return f"No matches for '{pattern}' in '{glob_pat}'"
    return "\n".join(matches)


def find_symbol(name: str) -> str:
    """Tìm nơi ĐỊNH NGHĨA symbol (hàm/struct). TODO (sau core): ctags/cscope."""
    raise NotImplementedError("TODO (sau core)")


def find_refs(name: str) -> str:
    """Tìm nơi THAM CHIẾU symbol. TODO (sau core): cscope."""
    raise NotImplementedError("TODO (sau core)")