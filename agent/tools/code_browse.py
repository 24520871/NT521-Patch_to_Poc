"""Nhóm code_browse (chạy trên HOST, miễn phí) — hiểu lỗi từ mã nguồn nhân.

Dùng để agent đọc diff bản vá và vùng mã liên quan trước khi viết PoC.
"""


def show_patch(bug_id: str) -> str:
    """Trả diff của commit vá cho bug_id.

    TODO Stage 3: tra commit_fix từ dataset; `git -C <kernel_src> show <commit_fix>`.
    """
    raise NotImplementedError("TODO Stage 3")


def read_file(path: str, start: int = 1, end: int | None = None) -> str:
    """Đọc mã theo khoảng dòng [start, end] để tránh tràn context.

    TODO Stage 3: đọc file trong kernel_src, kẹp theo start/end, kèm số dòng.
    """
    raise NotImplementedError("TODO Stage 3")


def grep_code(pattern: str, path_glob: str = "**") -> str:
    """Tìm pattern trong mã nhân, trả danh sách 'file:line'.

    TODO Stage 3: dùng ripgrep/grep -rn trong kernel_src theo path_glob.
    """
    raise NotImplementedError("TODO Stage 3")


def find_symbol(name: str) -> str:
    """Tìm nơi ĐỊNH NGHĨA symbol (hàm/struct). TODO (sau core): ctags/cscope."""
    raise NotImplementedError("TODO (sau core)")


def find_refs(name: str) -> str:
    """Tìm nơi THAM CHIẾU symbol. TODO (sau core): cscope."""
    raise NotImplementedError("TODO (sau core)")
