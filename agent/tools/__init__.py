"""agent.tools — 4 nhóm công cụ + bộ đăng ký TOOLS cho FUNCTION CALLING GỐC.

KHÔNG dùng MCP. TOOLS là danh sách JSON schema truyền thẳng vào tham số `tools` của
client.chat.completions.create(). Mỗi schema sinh TỪ docstring của hàm Python tương ứng.

Nhóm core (bật mặc định): code_browse, vm_manage, console.
Nhóm tùy chọn (ablation): gdb.

Dạng một tool schema:
    {"type": "function", "function": {
        "name": "run_cmd",
        "description": "<lấy từ docstring hàm>",
        "parameters": {"type": "object",
            "properties": {...}, "required": [...]}}}
"""

# TODO Stage 1-4:
#   - build_tool_schema(func): đọc docstring + annotations -> schema JSON.
#   - TOOLS_BY_GROUP: {"code_browse": [...], "vm_manage": [...], "console": [...], "gdb": [...]}.
#   - get_tools(config): gộp schema của các nhóm đang bật trong config.agent.tools.
#   - get_dispatch_table(config): {name -> callable} để loop.dispatch_tool_call dùng.

TOOLS_BY_GROUP: dict[str, list] = {
    "code_browse": [],
    "vm_manage": [],
    "console": [],
    "gdb": [],
}


def get_tools(config: dict) -> list[dict]:
    """Trả danh sách tool schema (JSON) của các nhóm đang bật. TODO Stage 1-4."""
    raise NotImplementedError("TODO")


def get_dispatch_table(config: dict) -> dict:
    """Trả map {tool_name -> hàm Python} cho các nhóm đang bật. TODO Stage 1-4."""
    raise NotImplementedError("TODO")
