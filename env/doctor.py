#!/usr/bin/env python3
"""doctor.py — kiểm tra Stage 0 đã hoàn thiện chưa (read-only, không sudo).

Đây là CỔNG XÁC NHẬN cho Stage 0 trong BUILD_PLAN §9:
    "môi trường build + QEMU + Python đều chạy; key đọc được từ env".

Chạy TRONG WSL2 (Ubuntu), sau khi đã `bash env/setup_stage0.sh`:

    python3 env/doctor.py          # hoặc: make doctor

Idempotent, chỉ ĐỌC trạng thái máy. Không cài gì, không ghi file.
Mã thoát: 0 nếu mọi mục BẮT BUỘC đạt (mục tùy chọn như KVM chỉ cảnh báo);
          1 nếu còn mục bắt buộc hỏng -> in gợi ý sửa.

Không phụ thuộc thư viện ngoài: import 'optional' được bọc try/except nên
chạy được ngay cả khi venv chưa cài requirements (sẽ báo FAIL đúng mục đó).
"""
from __future__ import annotations

import importlib
import os
import shutil
import sys

# ----- mã màu nhẹ (tắt nếu không phải TTY) -----------------------------------
_TTY = sys.stdout.isatty()
def _c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if _TTY else s
GREEN, YELLOW, RED, DIM = "32", "33", "31", "2"

# ----- gom kết quả -----------------------------------------------------------
_fail_required = 0  # số mục BẮT BUỘC hỏng -> quyết định exit code

def _row(status: str, label: str, hint: str = "") -> None:
    tail = f"  {_c(DIM, '— ' + hint)}" if hint else ""
    print(f"  {status}  {label}{tail}")

def ok(label: str, hint: str = "") -> None:
    _row(_c(GREEN, "[OK]  "), label, hint)

def warn(label: str, hint: str = "") -> None:
    _row(_c(YELLOW, "[WARN]"), label, hint)

def fail(label: str, hint: str = "") -> None:
    global _fail_required
    _fail_required += 1
    _row(_c(RED, "[FAIL]"), label, hint)

def section(title: str) -> None:
    print(f"\n==== {title} ====")


# ----- 1. tăng tốc QEMU (KVM) — TÙY CHỌN -------------------------------------
def check_kvm() -> None:
    section("1/5  Tăng tốc QEMU (KVM) — tùy chọn")
    dev = "/dev/kvm"
    if os.path.exists(dev):
        if os.access(dev, os.R_OK) and os.access(dev, os.W_OK):
            ok("/dev/kvm có và đọc/ghi được")
        else:
            warn("/dev/kvm có nhưng thiếu quyền RW",
                 "sudo usermod -aG kvm $USER; mở lại WSL")
    else:
        warn("không có /dev/kvm -> QEMU chạy TCG (chậm 5–20×)",
             "đặt vm.enable_kvm=false trong config, hoặc bật nested virt")


# ----- 2. công cụ build nhân + QEMU — BẮT BUỘC -------------------------------
# Tên lệnh -> gói apt (để in gợi ý khi thiếu).
REQUIRED_BINS = {
    "gcc": "build-essential", "make": "build-essential",
    "bc": "bc", "flex": "flex", "bison": "bison",
    "ld": "build-essential",
    "qemu-system-x86_64": "qemu-system-x86",
    "busybox": "busybox-static", "cpio": "cpio",
}
# Thiếu các lệnh này không chặn Stage 0, chỉ cảnh báo (dùng ở stage sau).
OPTIONAL_BINS = {
    "ccache": "ccache",   # tăng tốc build lại (Stage 5)
    "gdb": "gdb",         # nhóm tool gdb (Stage 8)
    "git": "git",         # clone cây nhân (Stage 5)
}

def check_binaries() -> None:
    section("2/5  Công cụ build nhân + QEMU (bắt buộc)")
    missing_pkgs: set[str] = set()
    for binname, pkg in REQUIRED_BINS.items():
        if shutil.which(binname):
            ok(binname)
        else:
            fail(f"thiếu {binname}", f"apt gói: {pkg}")
            missing_pkgs.add(pkg)
    for binname, pkg in OPTIONAL_BINS.items():
        if shutil.which(binname):
            ok(binname)
        else:
            warn(f"thiếu {binname} (tùy chọn)", f"apt gói: {pkg}")
    if missing_pkgs:
        print(_c(DIM, "    -> cài nhanh: sudo apt-get install -y "
                      + " ".join(sorted(missing_pkgs))))


# ----- 3. Python + requirements — BẮT BUỘC -----------------------------------
# module import -> tên hiển thị (cho gợi ý).
REQUIRED_MODULES = {
    "openai": "openai",
    "yaml": "pyyaml",
    "pexpect": "pexpect",
    "jsonschema": "jsonschema",
    "scipy": "scipy",
}

def check_python() -> None:
    section("3/5  Python + requirements (bắt buộc)")
    major, minor = sys.version_info[:2]
    if (major, minor) >= (3, 10):
        ok(f"Python {major}.{minor} (>= 3.10)")
    else:
        fail(f"Python {major}.{minor} quá cũ", "cần >= 3.10 (list[dict] | None, v.v.)")

    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    if in_venv:
        ok("đang trong virtualenv", sys.prefix)
    else:
        warn("KHÔNG ở trong .venv", "source .venv/bin/activate rồi chạy lại")

    missing: list[str] = []
    for mod, dist in REQUIRED_MODULES.items():
        try:
            importlib.import_module(mod)
            ok(f"import {mod}")
        except Exception:  # noqa: BLE001 — bất kỳ lỗi import nào đều là FAIL
            fail(f"không import được {mod}", f"pip gói: {dist}")
            missing.append(dist)
    if missing:
        print(_c(DIM, "    -> cài nhanh: pip install " + " ".join(missing)))


# ----- 4. config — BẮT BUỘC --------------------------------------------------
def _repo_root() -> str:
    # doctor.py nằm trong env/ -> repo root là thư mục cha.
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def check_config() -> None:
    section("4/5  Config")
    root = _repo_root()
    example = os.path.join(root, "config", "config.example.yaml")
    real = os.path.join(root, "config", "config.yaml")
    if os.path.isfile(example):
        ok("config/config.example.yaml có")
    else:
        fail("thiếu config/config.example.yaml", "repo hỏng? kiểm git status")
    if os.path.isfile(real):
        ok("config/config.yaml có")
    else:
        fail("thiếu config/config.yaml",
             "cp config/config.example.yaml config/config.yaml rồi sửa paths.*")


# ----- 5. khóa API — BẮT BUỘC ------------------------------------------------
def check_api_key() -> None:
    section("5/5  Khóa API (từ env, KHÔNG commit)")
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if key:
        ok(f"DEEPSEEK_API_KEY đã set (độ dài {len(key)})")
        if not key.startswith("sk-"):
            warn("key không bắt đầu bằng 'sk-'", "kiểm lại đã dán đúng key chưa")
    else:
        fail("DEEPSEEK_API_KEY chưa set",
             "export DEEPSEEK_API_KEY=sk-...  (thêm vào ~/.bashrc cho tiện)")


def main() -> int:
    print("K-REPRO — Stage 0 doctor (kiểm môi trường WSL2)")
    check_kvm()
    check_binaries()
    check_python()
    check_config()
    check_api_key()

    section("Kết luận")
    if _fail_required == 0:
        print(_c(GREEN, "  Stage 0 ĐẠT — môi trường build + QEMU + Python + key đều sẵn sàng."))
        print(_c(DIM, "  (Cảnh báo KVM nếu có chỉ làm QEMU chậm, không chặn.)"))
        return 0
    print(_c(RED, f"  Stage 0 CHƯA đạt — còn {_fail_required} mục bắt buộc hỏng (xem [FAIL] ở trên)."))
    print(_c(DIM, "  Sửa theo gợi ý rồi chạy lại: python3 env/doctor.py"))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
