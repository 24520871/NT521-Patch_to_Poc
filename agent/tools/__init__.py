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

from __future__ import annotations

import inspect
from typing import Any, Callable

from agent.tools.code_browse import grep_code, read_file, show_patch
from agent.tools.console import read_dmesg, run_cmd, send_signal
from agent.tools.vm_manage import compile_and_upload, reset_vm, start_vm, stop_vm

_TYPE_MAP: dict[Any, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
}


def build_tool_schema(func: Callable[..., Any]) -> dict[str, Any]:
    """Sinh schema JSON OpenAI function calling từ signature + docstring của hàm."""
    sig = inspect.signature(func)
    properties: dict[str, dict[str, Any]] = {}
    required: list[str] = []

    for name, param in sig.parameters.items():
        ann = param.annotation
        json_type = _TYPE_MAP.get(ann, "string")
        properties[name] = {"type": json_type}
        if param.default is inspect.Parameter.empty:
            required.append(name)

    doc = (inspect.getdoc(func) or "").strip()
    description = doc.splitlines()[0] if doc else func.__name__

    return {
        "type": "function",
        "function": {
            "name": func.__name__,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


_CODE_BROWSE_FUNCS = [show_patch, read_file, grep_code]
_VM_MANAGE_FUNCS = [start_vm, reset_vm, stop_vm, compile_and_upload]
_CONSOLE_FUNCS = [run_cmd, read_dmesg, send_signal]

TOOLS_BY_GROUP: dict[str, list[dict[str, Any]]] = {
    "code_browse": [build_tool_schema(fn) for fn in _CODE_BROWSE_FUNCS],
    "vm_manage": [build_tool_schema(fn) for fn in _VM_MANAGE_FUNCS],
    "console": [build_tool_schema(fn) for fn in _CONSOLE_FUNCS],
    "gdb": [],
}

_DISPATCH_BY_GROUP: dict[str, dict[str, Callable[..., Any]]] = {
    "code_browse": {fn.__name__: fn for fn in _CODE_BROWSE_FUNCS},
    "vm_manage": {fn.__name__: fn for fn in _VM_MANAGE_FUNCS},
    "console": {fn.__name__: fn for fn in _CONSOLE_FUNCS},
    "gdb": {},
}


def get_tools(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Trả danh sách tool schema (JSON) của các nhóm đang bật."""
    enabled = (config or {}).get("agent", {}).get("tools", {
        "code_browse": True,
        "vm_manage": True,
        "console": True,
        "gdb": False,
    })
    out: list[dict[str, Any]] = []
    for group_name, schemas in TOOLS_BY_GROUP.items():
        if enabled.get(group_name, False):
            out.extend(schemas)
    return out


def get_dispatch_table(config: dict[str, Any]) -> dict[str, Callable[..., Any]]:
    """Trả map {tool_name -> hàm Python} cho các nhóm đang bật."""
    enabled = (config or {}).get("agent", {}).get("tools", {
        "code_browse": True,
        "vm_manage": True,
        "console": True,
        "gdb": False,
    })
    table: dict[str, Callable[..., Any]] = {}
    for group_name, funcs in _DISPATCH_BY_GROUP.items():
        if enabled.get(group_name, False):
            table.update(funcs)
    return table