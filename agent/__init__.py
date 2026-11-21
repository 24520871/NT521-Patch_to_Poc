"""K-REPRO agent package.

Thành phần:
- llm_client: bọc DeepSeek (OpenAI-compatible) + function calling GỐC + đếm token/cost.
- loop:       vòng lặp agent cho MỘT lỗi (run_one).
- detect:     detect_crash() — HÀM DÙNG CHUNG với experiments/evaluate.py.
- tools/:     4 nhóm công cụ (code_browse, vm_manage, console, gdb).
"""
