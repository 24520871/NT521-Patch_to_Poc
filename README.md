# NT521-Patch_to_Poc — K-REPRO (bản thu nhỏ)

Tái hiện (reproduce) lỗ hổng **N-day đã có bản vá công khai** của nhân Linux (nguồn KernelCTF)
bằng một **LLM agent**. Mục đích **học thuật / phòng thủ**. Bản thu nhỏ của K-REPRO.

> **Trạng thái:** mới dựng *skeleton* (cấu trúc + stub có docstring). Chưa điền logic thật.
> Xem **[BUILD_PLAN.md](BUILD_PLAN.md)** để biết kế hoạch và checklist từng stage.

## Cốt lõi kỹ thuật
- **LLM:** DeepSeek Flash qua API **tương thích chuẩn OpenAI** (`https://api.deepseek.com/v1`, model `deepseek-flash`).
- **Nối LLM ↔ công cụ:** **function calling GỐC** (trường `tools` / `tool_calls` của API).
  **KHÔNG dùng MCP, KHÔNG tự parse JSON.** (Bài báo K-REPRO gốc dùng FastMCP/MCP server; bản mini
  này cố ý đơn giản hóa sang function calling gốc cho nhẹ và dễ debug.)
- **Khóa API:** đọc từ biến môi trường `DEEPSEEK_API_KEY`. Không hardcode, không commit.
- **Hạ tầng:** 1 máy Linux có KVM (ở đây: **WSL2**). Chạy **tuần tự 1 VM/lần**, build 1 nhân/lỗi
  tại `git checkout <commit_fix>^`, dùng snapshot để reset nhanh.

## Ranh giới an toàn (BẮT BUỘC)
- Chỉ lỗi N-day có commit vá công khai.
- Mọi PoC **chỉ chạy trong VM QEMU cô lập, KHÔNG mạng ra ngoài**.
- Repo **không chứa** exploit/PoC/ảnh nhân/rootfs/snapshot/log/`config.yaml` (xem `.gitignore`).

## Cấu trúc nhanh
```
config/     schemas/     dataset/
agent/      -> llm_client, loop, detect (detect_crash dùng chung), tools/{code_browse,vm_manage,console,gdb}
env/        -> build_kernel.sh, build_rootfs.sh, make_snapshot.sh, prepare_dataset.py
experiments/-> run_experiment, evaluate, report, ablation
results/    -> output mỗi lỗi: result.json, run.jsonl, poc.c, console.log, analysis.md (gitignored)
```

**Dataset:** ưu tiên **thuần OOB non-race**. KernelCTF chỉ có ~15–16 ca OOB nên số lỗi thực tế
có thể ~10–15 (vẫn đạt mức "đủ tốt" ≥10).

## Bắt đầu (tóm tắt — chi tiết trong BUILD_PLAN.md)
```bash
# Trong WSL2:
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config/config.example.yaml config/config.yaml   # sửa đường dẫn theo máy
export DEEPSEEK_API_KEY=sk-...                      # KHÔNG ghi vào file
make env && make run && make eval && make report
```
