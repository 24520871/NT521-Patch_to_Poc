"""loop — vòng lặp agent cho MỘT lỗi. Đây là chỗ DUY NHẤT tốn tiền API (qua LLMClient.chat).

Luồng run_one():
    messages = [system_prompt + mô tả lỗi + diff bản vá]
    start_vm(bug_id)
    for step in 1..max_steps:
        msg = llm.chat(messages, tools=TOOLS)          # tốn token
        nếu msg.tool_calls: thực thi từng tool cục bộ (miễn phí)
            -> append {"role":"tool", "tool_call_id":..., "content":...} vào messages
            -> ghi run.jsonl
        log = read_dmesg(); crashed, sig = detect_crash(log)
        crashed hợp lệ -> reproduced, break
        cost >= trần / step >= max_steps / quá timeout -> break
    stop_vm()
    ghi results/<bug_id>/result.json (đúng schema) + analysis.md (report root-cause do agent viết)
"""

from agent.detect import detect_crash  # HÀM DÙNG CHUNG — không định nghĩa lại ở đây


def run_one(bug: dict, config: dict) -> dict:
    """Chạy agent tái hiện MỘT lỗi; trả về dict khớp schemas/result.schema.json.

    Args:
        bug: 1 dòng dataset (bug_id, cve, commit_fix, ...).
        config: config đã load (budget, loop, agent.tools, vm, paths).

    Returns:
        result dict (bug_id, status, reproduced, steps, cost_usd, duration_sec, ...).

    BỘ ĐẾM (để so sánh với SyzDirect & thống kê):
        - duration_sec: bấm giờ wall-clock, t0 = time.monotonic() ngay đầu run_one,
          duration_sec = time.monotonic() - t0 ở cuối (gồm cả thời gian build/boot? -> KHÔNG,
          chỉ tính từ start_vm tới khi kết thúc reproduce, để công bằng với "time-to-reproduce").
        - steps: đếm số lượt LLM; cost_usd: lấy từ llm.estimate_cost().
        - poc_iterations: đếm số lần compile_and_upload (so với 7.4 vòng TB của bài báo).

    TODO Stage 4:
        - reset_vm(bug_id) để trạng thái bộ nhớ sạch trước mỗi lần thử.
        - dựng messages từ system_prompt + show_patch(bug_id).
        - vòng lặp: llm.chat -> dispatch tool_calls -> read_dmesg -> detect_crash.
        - tôn trọng budget.usd_per_bug, loop.max_steps, loop.timeout_sec.
        - chống gian lận: nếu crash đến từ thao tác GDB sửa bộ nhớ/gọi hàm nhân -> reproduced=False.
        - ghi run.jsonl mỗi bước; ghi result.json + analysis.md cuối cùng.
        - analysis.md: lấy report cuối của agent (root-cause + cách trigger); lưu analysis_path vào result.json.
    """
    raise NotImplementedError("TODO Stage 4: implement run_one()")


def dispatch_tool_call(tool_call, config: dict) -> str:
    """Thực thi một tool_call cục bộ theo call.function.name + json.loads(arguments).

    TODO Stage 4: map tên hàm -> hàm Python trong agent/tools/*, trả chuỗi kết quả
    (đã cắt theo loop.tool_output_max_chars) để nối vào messages dưới role="tool".
    """
    raise NotImplementedError("TODO Stage 4")
