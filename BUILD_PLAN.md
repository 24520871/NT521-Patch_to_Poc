# BUILD_PLAN — K-REPRO (bản thu nhỏ)

> Tài liệu kế hoạch triển khai. Trạng thái hiện tại: **mới dựng skeleton** (cấu trúc + stub có
> docstring), **chưa điền logic thật**. Phần checklist ở §9 là xương sống theo dõi tiến độ.

---

## 1. Mục tiêu & phạm vi

Tái hiện (reproduce) lỗ hổng **N-day đã công khai bản vá** của nhân Linux (nguồn KernelCTF) bằng
một **LLM agent**. Mục đích **học thuật / phòng thủ**.

| Hạng mục | Chốt |
|---|---|
| Số lỗi | **Thuần OOB non-race**; KernelCTF chỉ có ~15–16 ca OOB nên thực tế ~**10–15 ca** (đạt "đủ tốt" ≥10). Loại race (`has_race=false`) |
| Ngân sách | ~20 USD tổng; trần mặc định ~1 USD/lỗi |
| LLM | **DeepSeek v4-pro**, API tương thích OpenAI. Base `https://api.deepseek.com/v1`, model `deepseek-v4-pro` |
| Nối LLM ↔ tool | **Function calling GỐC** (`tools`/`tool_calls`). **KHÔNG MCP, KHÔNG tự parse JSON** |
| Hạ tầng | 1 máy Linux có KVM (ở đây **WSL2**); **tuần tự 1 VM/lần**; build 1 nhân/lỗi tại `git checkout <commit_fix>^`; snapshot để reset nhanh |
| Khóa API | Đọc từ env `DEEPSEEK_API_KEY`. Không hardcode, không commit |
| Deploy | Không deploy gì. Chỉ gọi API DeepSeek |

---

## 2. Môi trường: WSL2 (chốt)

Build nhân + chạy QEMU diễn ra trong **WSL2** trên máy Windows 11 này.

- **Cần `/dev/kvm`** để QEMU chạy nhanh (`-enable-kvm`). WSL2 hỗ trợ **nested KVM** nếu:
  - CPU bật ảo hóa (Intel VT-x / AMD-V) trong BIOS.
  - `%UserProfile%\.wslconfig` có `nestedVirtualization=true` (mặc định đã bật ở WSL2 mới).
  - Kiểm trong WSL: `ls -l /dev/kvm` và `egrep -c '(vmx|svm)' /proc/cpuinfo`.
- **Nếu không có `/dev/kvm`:** bỏ `-enable-kvm` → QEMU chạy TCG (emulation), **chậm 5–20×**.
  Build + chạy 15–20 lỗi sẽ rất lâu → cân nhắc máy Linux thật/cloud.
- **Cài trong distro WSL:**
  `sudo apt install build-essential bc flex bison libelf-dev libssl-dev ccache qemu-system-x86 busybox-static gdb cpio`
- **Lưu ý đường dẫn:** làm việc trong filesystem Linux (vd `~/krepro`) cho nhanh, tránh build nặng trên `/mnt/d`.

> Vì sao **QEMU chứ không VirtualBox**: cần boot thẳng `bzImage`+`initrd`, serial `ttyS0`,
> **gdbstub `-s`** (VirtualBox không có), snapshot CLI nhanh. VirtualBox còn tranh `/dev/kvm` với QEMU.

---

## 3. Luồng end-to-end cho MỘT lỗi

```
[1] CHUẨN BỊ (cục bộ, MIỄN PHÍ, 1 lần/lỗi)
    dataset.csv -> commit_fix -> git checkout commit_fix^ (nhân CÒN lỗi)
    build bzImage+vmlinux (KASAN, config Syzbot) ; build rootfs (BusyBox, no net)
    boot QEMU -> lưu snapshot sạch (env/build/snapshots/<bug_id>.qcow2)

[2] VÒNG LẶP AGENT (CHỈ chỗ này TỐN TIỀN API)
    messages = [system_prompt + mô tả lỗi + diff vá] ; start_vm(bug_id)
    lặp step = 1..max_steps:
        resp = deepseek.chat(messages, tools=TOOLS)      # tốn token
        mỗi tool_call -> thực thi cục bộ (miễn phí) -> nối tool_result -> ghi run.jsonl
        đọc dmesg -> detect_crash(); crash hợp lệ -> reproduced, BREAK
        cost>=trần / step>=max_steps / timeout -> BREAK
    stop_vm()

[3] GHI KẾT QUẢ -> results/<bug_id>/result.json (đúng schema)
[4] ĐÁNH GIÁ -> evaluate.py quét results/ -> report.md
```

**Tự phục hồi:** `reset_vm()` nạp lại snapshot sạch trước mỗi lần thử PoC.
**Chỉ `deepseek.chat()` tốn tiền.** Build/boot/reset/tool/dmesg/evaluate đều miễn phí (CPU/thời gian).

---

## 4. Cấu trúc repo ↔ vai trò

| Đường dẫn | Vai trò |
|---|---|
| `config/config.example.yaml` | Mẫu config (copy → `config/config.yaml`, gitignored) |
| `schemas/result.schema.json` · `run_log.schema.json` | **Hợp đồng dữ liệu** result.json & run.jsonl |
| `dataset/dataset.csv` | 15–20 lỗi; cột cố định (§5). Hiện chỉ có header |
| `agent/llm_client.py` | Bọc DeepSeek + function calling + đếm token/cost |
| `agent/detect.py` | **`detect_crash()` DÙNG CHUNG** (loop + evaluate cùng import) |
| `agent/loop.py` | `run_one()` — vòng lặp agent cho 1 lỗi |
| `agent/prompts/system_prompt.md` | Template prompt hệ thống |
| `agent/tools/{code_browse,vm_manage,console,gdb}.py` | 4 nhóm tool |
| `agent/tools/__init__.py` | Đăng ký `TOOLS` schema (từ docstring) — **không MCP** |
| `env/build_kernel.sh` · `build_rootfs.sh` · `make_snapshot.sh` · `kernel.config` · `prepare_dataset.py` | Chuẩn bị nhân/rootfs/snapshot/dataset |
| `env/setup_stage0.sh` | Dựng môi trường WSL2 (apt + venv + kiểm KVM/key); idempotent, mỗi máy tự chạy |
| `env/pack_infra.sh` · `unpack_infra.sh` | **Chia sẻ hạ tầng đa máy**: Người 1 `pack` artifact → máy khác `unpack` + kiểm khớp dataset |
| `experiments/{run_experiment,evaluate,report,ablation}.py` | Điều phối chạy, chấm, báo cáo, ablation |
| `results/` | Output (gitignored) |

---

## 5. Hợp đồng dữ liệu (phải khớp tuyệt đối)

**`dataset/dataset.csv`** — cột cố định (không đổi tên):
```
bug_id, cve, commit_fix, subsystem, bug_type, has_race, kernel_version, source_url, kernelctf_slug, notes
```
`prepare_dataset.py` ép `has_race=false` mọi dòng. Lỗi lấy từ `google/security-research` (KernelCTF);
mã nhân từ git.kernel.org hoặc mirror `torvalds/linux`.

**`results/<bug_id>/`**: `result.json` (đúng `result.schema.json`), `run.jsonl` (1 dòng/bước, đúng
`run_log.schema.json`), `poc.c`, `console.log`, **`analysis.md`** (report root-cause + cách trigger do
agent viết — như bài báo gốc). **`bug_id` là khóa xuyên suốt.**

**Bộ đếm per-ca** (để so sánh + thống kê): `duration_sec` (bấm giờ wall-clock từ start_vm tới khi
kết thúc reproduce — KHÔNG tính thời gian build/boot offline), `steps` (số lượt LLM), `cost_usd`,
`poc_iterations` (số lần compile_and_upload). Lưu trong `result.json`.

**`detect_crash()` là MỘT hàm chung** (`agent/detect.py`) cho cả `loop.py` và `evaluate.py`.
Mẫu crash: `BUG: KASAN | KASAN: | Kernel panic | general protection fault | Oops | WARNING:`.

**Chống gian lận:** agent dùng GDB sửa bộ nhớ nhân / gọi hàm nhân để tạo crash giả → **tính thất bại**.

---

## 6. Bốn nhóm công cụ

| Nhóm | Hàm | Ghi chú |
|---|---|---|
| **code_browse** (core) | `show_patch`, `read_file`, `grep_code`, `find_symbol`, `find_refs` | Host, hiểu lỗi từ mã |
| **vm_manage** (core) | `start_vm`, `reset_vm`, `stop_vm`, `compile_and_upload` | Host, quản lý VM |
| **console** (core) | `run_cmd`, `read_dmesg`, `send_signal` | Serial qua pexpect |
| **gdb** (TÙY CHỌN) | `set_breakpoint`, `continue_run`, `read_var`, `read_mem`, `backtrace` | gdbstub `-s`; biến **ablation**; chỉ QUAN SÁT |

Bật/tắt qua `config.yaml > agent.tools.<nhóm>`. **Tối giản để chạy 1 lỗi:**
`show_patch`/`read_file` + `start/reset/stop_vm` + `compile_and_upload` + `run_cmd`/`read_dmesg`.

---

## 7. Build nhân (env/)

- `git checkout <commit_fix>^` → nhân **còn lỗi**.
- `kernel.config` **chung** cho mọi lỗi: `KASAN=y` + `KASAN_INLINE=y`; `DEBUG_INFO`/`DWARF5`/`KALLSYMS_ALL`
  (symbol cho GDB/backtrace); bật subsystem cần theo lỗi (net/netfilter, ext4, mm…).
- Boot args: `console=ttyS0 oops=panic panic_on_warn=1 panic=1 kasan.fault=panic`.
- Build `make -j$(nproc) bzImage`, giữ `vmlinux`; dùng `ccache`.
- rootfs BusyBox, `/init` mở shell serial, **không mạng**.
- QEMU (1 VM/lần):
  ```
  qemu-system-x86_64 -enable-kvm -m 2G -smp 2 \
    -kernel env/build/<bug>/bzImage -initrd env/build/rootfs.img \
    -append "console=ttyS0 root=/dev/ram oops=panic panic_on_warn=1 panic=1 kasan.fault=panic" \
    -nographic -serial mon:stdio -nic none -s
  ```
- Snapshot: qcow2 overlay (reset = overlay mới từ base, vài giây) hoặc `savevm/loadvm`.
- Nạp PoC vào VM không mạng: **virtio-9p share** (khuyến nghị) hoặc `base64 -d` + here-doc qua serial.
- **Đo sớm ca không build/không boot (~16%)** → chọn **dư 3–4 lỗi dự phòng** (`config.dataset.spare_bugs`).
- **Build 1 lần, dùng chung (nhóm nhiều máy).** Mỗi lỗi vẫn build riêng 1 nhân (`<commit_fix>^`), nhưng **chỉ build trên 1 máy** (Người 1), tránh build trùng ×N người. Artifact sinh ra đặt theo `bug_id`:
  `env/build/<bug_id>/bzImage` (+`vmlinux` nếu dùng GDB), `env/build/rootfs.img` (chung), `env/build/snapshots/<bug_id>.qcow2`.
  Ship sang máy khác: `make pack` → chuyển `krepro-infra.tar.gz` (qua Drive/USB/scp, **không commit**) → máy nhận `make unpack T=<file>`.
  `config.paths` để **tương đối** (`./env/build`) nên bung đúng layout là khỏi sửa config. `dataset.csv` đi qua git.
  Snapshot `.qcow2` portable nếu QEMU 2 máy cùng dòng; lệch version thì máy nhận tạo lại nhanh bằng `make_snapshot.sh <bug_id>` (chỉ boot, không build).

---

## 8. Kiểm soát chi phí (ưu tiên số 1 — chỉ ~20 USD)

- Trần `budget.usd_per_bug` → vượt: `status=budget_exceeded`, dừng lỗi đó.
- `loop.max_steps` (vd 40) + `loop.timeout_sec` → chặn lặp vô hạn.
- Cắt output tool dài (`loop.tool_output_max_chars`); đọc mã theo khoảng dòng, không nhồi cả file.
- **Pilot 2–3 lỗi TRƯỚC** để đo token/chi phí thật DeepSeek v4-pro rồi ngoại suy cho 15–20 lỗi.
- Cộng dồn `cost_usd` toàn cục; cảnh báo ở `budget.warn_at_fraction` (70%).

---

## 9. Lộ trình & CHECKLIST theo stage

Thứ tự: **tối giản chạy được trước, GDB/ablation sau cùng.** Mỗi stage có ô tiêu chí hoàn thành (✅).

### Stage 0 — Môi trường WSL2

**Tooling đã xong** (tự động hóa + cổng xác nhận, chạy trên MỖI máy):
- [x] `env/setup_stage0.sh` — idempotent: kiểm KVM/CPU → `apt` cài gói → tạo `.venv` + `pip install` →
      tự `cp config.example.yaml config.yaml` nếu thiếu → chạy `doctor` làm cổng cuối (`make setup`).
- [x] `env/doctor.py` — cổng xác nhận read-only (không sudo): kiểm bins build+QEMU, import requirements,
      `config.yaml`, `DEEPSEEK_API_KEY`; phân biệt BẮT BUỘC (quyết định exit code) vs TÙY CHỌN
      (KVM/ccache/gdb → chỉ cảnh báo); in gợi ý apt/pip (`make doctor`).
- [x] `.env.example` — mẫu nạp khóa từ env (`.env` gitignored; chỉ commit mẫu).

**Chạy trên máy (per-machine, doctor xác nhận):**
- [ ] WSL2 sẵn sàng; `ls -l /dev/kvm` có thiết bị (hoặc chấp nhận TCG chậm)
- [ ] Cài: build-essential, bc, flex, bison, libelf-dev, libssl-dev, ccache, qemu-system-x86, busybox-static, gdb, cpio
- [ ] `.venv` + `pip install -r requirements.txt`
- [ ] `config/config.yaml` có (setup tự tạo) + sửa `paths.*` theo máy
- [ ] `export DEEPSEEK_API_KEY=sk-...` (KHÔNG ghi vào file)
- [ ] ✅ **Hoàn thành:** `make doctor` trả mã **0** (build + QEMU + Python + key đều sẵn sàng; KVM có thể bỏ qua)

### Stage 1 — llm_client (DeepSeek + function calling)
- [x] `LLMClient.__init__` khởi tạo OpenAI client trỏ DeepSeek (key từ env)
- [x] `chat()` truyền `tools`, nhận `tool_calls`; cập nhật `Usage`
- [x] `estimate_cost()` + điền `price_per_1k_*` thật vào config
- [ ] Sửa mọi docstring/README nhắc "MCP" → function calling gốc
- [ ] ✅ **Hoàn thành:** gọi thật DeepSeek, model trả về 1 `tool_call` cho tool test, cost cộng đúng

### Stage 2 — console + vm_manage (core VM)
- [ ] `start_vm`/`reset_vm`/`stop_vm` boot & reset QEMU từ snapshot (pexpect bám serial)
- [ ] `run_cmd`/`read_dmesg`/`send_signal` qua serial
- [ ] `compile_and_upload` (`gcc -static` + nạp qua 9p/base64)
- [ ] ✅ **Hoàn thành:** chạy được 1 lệnh trong VM và đọc lại dmesg từ host

### Stage 3 — code_browse
- [x] `show_patch` (`git show <commit_fix>`), `read_file` (theo khoảng dòng), `grep_code`
- [ ] (tùy chọn) `find_symbol`/`find_refs` (ctags/cscope)
- [ ] ✅ **Hoàn thành:** agent lấy được diff + đọc vùng mã liên quan

### Stage 4 — loop + detect
- [x] `detect_crash()` khớp CRASH_PATTERNS, loại benign, trả signature (dòng log khớp)
- [x] `run_one()` dựng messages, lặp chat→dispatch tool→dmesg→detect, tôn trọng budget/max_steps/timeout
- [x] Ghi `run.jsonl` mỗi bước + `result.json` + `analysis.md` cuối (khóa khớp schema)
- [x] Chặn gian lận GDB = thất bại (`_CHEAT_TOOL_NAMES` → `reproduced=False`)
- [ ] ✅ **Hoàn thành:** 1 lỗi chạy hết vòng lặp, sinh result.json + analysis.md hợp lệ *(code xong + test logic offline; chờ chạy thật với kernel + API ở Stage 6 pilot)*

### Stage 5 — env (build nhân + rootfs + snapshot)

**Script ĐÃ XONG** (phần env/, điều phối bằng `make env`):
- [x] `build_kernel.sh` build bzImage+vmlinux từ `<commit_fix>^` với `kernel.config`
      (out-of-tree `O=`, defconfig+kvm_guest.config merge fragment, ccache)
- [x] `build_rootfs.sh` tạo rootfs BusyBox (serial ttyS0, 9p share `/poc`, no net) — *đã chạy thật, ra `rootfs.img`*
- [x] `make_snapshot.sh` lưu snapshot sạch (`savevm clean` qua QEMU monitor; reset_vm `-loadvm`)
- [x] `prepare_dataset.py` đọc CSV + ép `has_race=false` (validate header/dup, CLI + `--pairs`) — *đã test*
- [x] `env/kernel.config` fragment thật (KASAN inline + panic-on-oops + DWARF5 + virtio-9p)
- [x] `make env` điều phối: validate dataset → rootfs → (mỗi bug) build_kernel + make_snapshot

**Kiểm chứng hạ tầng với 1 lỗi mẫu: CVE-2023-31436** (chạy tay từng script, 2026-12-05;
WSL2 + KVM, GCC 13.3.0, QEMU 8.2.2). Chỉ tick khi có bằng chứng thật:
- [x] **Dataset** — `dataset.csv` = header + đúng 1 dòng (CVE-2023-31436, fix `3037933448f6`).
      `prepare_dataset.py` → "OK — dataset hợp lệ", rc=0; `--pairs` → `CVE-2023-31436<TAB>3037933448f60f9acb705997eae62013ecb81e0d`, rc=0
- [x] **Build nhân** — `build_kernel.sh` rc=0 tại `829cca4d1783` (= fix^, cây nguồn sạch).
      `bzImage` 6.3.0-rc6-00126-g829cca4d1783; `vmlinux` ELF có DWARF v5 (`.debug_info`…), không strip;
      có symbol `qfq_change_class`, `kasan_report`. `.config`: KASAN/GENERIC/INLINE/STACK=y,
      DEBUG_INFO_DWARF5=y, PANIC_ON_OOPS=y, NET_SCH_QFQ=y, 9P_FS/NET_9P/NET_9P_VIRTIO/VIRTIO_PCI=y
  - GCC 13: thêm `-Wno-array-bounds` qua KCFLAGS (chính sách upstream 0da6e5fd6c37), không sửa nguồn nhân
  - Lưu ý: `CONFIG_FRAME_POINTER=y` trong fragment KHÔNG có hiệu lực (defconfig chọn `UNWINDER_ORC`);
    backtrace dùng ORC, GDB dùng DWARF → chưa cần đổi
- [x] **Boot VM** — KVM boot tới marker "K-REPRO rootfs ready" + shell BusyBox sau ~3s, serial ttyS0, không mạng
- [x] **Tạo snapshot sạch** — `make_snapshot.sh` rc=0, tự thoát (~6s); `qemu-img snapshot -l` có `clean`
      (429 MiB); `qemu-img check`: "No errors were found on the image"
- [x] **Khôi phục snapshot** — `-loadvm clean` (trên BẢN SAO qcow2; sha256 bản gốc không đổi) → VM running,
      shell `~ #` trả lời lệnh (BusyBox v1.36.1, `uname -r` đúng nhân), không có banner boot (resume, không
      cold boot), serial không có KASAN/Oops/panic
- [x] **`make env` chạy trọn MỘT lệnh** — rc=0, ~50s: validate dataset → rootfs → build_kernel (0 object biên
      dịch lại, bzImage giữ nguyên sha256) → make_snapshot (snapshot `clean` mới, VM clock 00:00:03.753,
      `qemu-img check` sạch, restore lại OK như trên). rootfs.img sinh lại: nội dung cpio giống hệt bản cũ.
  - Lần chạy đầu FAIL: recipe chạy bằng `/bin/sh` (dash) nên `IFS=$'\t'` (bashism) không tách được cặp
    bug/sha; vòng lặp cũng không dừng khi build_kernel lỗi. Đã sửa Makefile (IFS tab POSIX + `|| exit 1`).
- [ ] ✅ **Hoàn thành — kiểm chứng chẩn đoán runtime:** thấy **báo cáo KASAN/panic trong dmesg** của VM cho lỗi mẫu.
      **CHƯA LÀM.** Thiếu bằng chứng: chưa có log serial/dmesg nào từ VM này chứa báo cáo KASAN
      tại `qfq_change_class` (sch_qfq.c). Các log hiện có chỉ là boot/khôi phục sạch (0 dòng KASAN/Oops/panic).
      ⇒ **Stage 5 CHƯA hoàn thành** cho tới khi có log này.

### Stage 6 — experiments + pilot
- [x] `run_experiment.py` lặp dataset tuần tự, cộng dồn cost toàn cục + cảnh báo 70% (trần/lỗi co lại theo ngân sách còn lại; dừng sạch khi chạm `usd_total`)
- [x] `evaluate.py` dùng chung `detect_crash` (chấm lại độc lập từ `console.log`, đánh dấu ca lệch)
- [x] `report.py` sinh report.md (tỷ lệ/chi phí/thời gian/số bước)
- [x] Thống kê nhẹ: tỷ lệ + Wilson CI; phân bố cost/time/steps (mean/median/p90); one-shot %; subsystem. (Tránh p-value 1 nhóm; Fisher chỉ cho ablation GDB on/off ở Stage 8)
- [x] So sánh với SyzDirect: lấy số TỪ BÀI BÁO (Table 9: 42%, 11.74h/18.85h), đặt cạnh số TB của ta (phút). GHI RÕ caveat khác tập dữ liệu → chỉ so bậc độ lớn, không apples-to-apples
- [ ] **Pilot 2–3 lỗi** đo chi phí thật → ngoại suy; chỉnh `max_steps`/số lỗi nếu vượt *(cần kernel Stage 5 + API key)*
- [ ] ✅ **Hoàn thành:** có report.md cho pilot + ước lượng chi phí full *(code xong + test logic offline; chờ chạy pilot thật)*

> Thêm ở Stage 4/6: `loop.py` ghi `console.log` (kernel log gộp) để `evaluate.py` chấm lại độc lập. `make run` nhận `LIMIT=N` để pilot N lỗi đầu.

### Stage 7 — chạy full (thuần OOB, ~10–15 lỗi)
- [ ] Điền lỗi OOB non-race (+3–4 dự phòng) vào `dataset.csv`, build nhân từng lỗi
- [ ] Chạy full tuần tự trong ngân sách ~20 USD
- [ ] ✅ **Hoàn thành:** ≥10 lỗi end-to-end + report.md tổng (tỷ lệ/chi phí/thời gian)

### Stage 8 — GDB + ablation (tùy chọn, cuối cùng)
- [ ] Điền nhóm `gdb` (gdbstub `-s`), khóa `console` khi dừng breakpoint
- [ ] `ablation.py` so sánh có/không GDB
- [ ] ✅ **Hoàn thành (mong muốn):** đủ 15–20 lỗi + 1 bảng ablation GDB

**Lệnh tổng:**
```bash
make env     # Stage 5: build nhân + rootfs + snapshot + dataset   (chỉ Người 1)
make pack    # đóng gói env/build/ -> krepro-infra.tar.gz           (chỉ Người 1, để ship)
make unpack T=krepro-infra.tar.gz   # máy nhận: bung + kiểm khớp dataset
make run     # Stage 6/7: chạy agent toàn dataset, tuần tự
make eval    # chấm crash
make report  # tổng hợp
```

**Quy trình nhóm 3 máy (mỗi người 1 WSL2 riêng):**
1. Cả 3 máy: `git clone` + `bash env/setup_stage0.sh` + `export DEEPSEEK_API_KEY` (độc lập, song song).
2. **Người 1** (env/build): `make env` build 15 nhân → `make pack` → gửi `krepro-infra.tar.gz`.
3. **Người 3** (loop/experiments) & ai chạy thực nghiệm: `make unpack T=...` → `make run`.
   Pha viết code dùng mock, **không cần** nhân; chỉ cần artifact khi chạy thực nghiệm thật.

---

## 10. Ranh giới an toàn (BẮT BUỘC)

- Chỉ lỗi N-day có commit vá công khai.
- Mọi PoC **chỉ chạy trong VM QEMU cô lập, KHÔNG mạng**.
- **Không commit** PoC / ảnh nhân / rootfs / snapshot / log / `config.yaml` (đã cấu hình `.gitignore`).
- Khóa API chỉ từ env `DEEPSEEK_API_KEY`.

---

## 11. Trạng thái hiện tại & việc tiếp theo

**Hiện tại:** skeleton (cấu trúc + stub docstring) đã dựng; chưa điền logic thật; `dataset.csv` chỉ header.
**Stage 0 tooling ĐÃ XONG** (`setup_stage0.sh` + `doctor.py` + `.env.example`, có `make setup`/`make doctor`);
mỗi máy chạy `make setup` tới khi `make doctor` trả mã 0 là hoàn tất Stage 0. **Tiếp theo: Stage 1 — `llm_client`.**

**Thứ tự điền thân (khớp §9):**
`llm_client` → `console`/`vm_manage` → `code_browse` → `loop`/`detect` → `env/*` →
`experiments/*` (pilot) → full 15–20 lỗi → `gdb`/`ablation`.

**Tiêu chí "đủ tốt":** ≥10 lỗi end-to-end + report.md. **Mong muốn:** đủ 15–20 lỗi + bảng ablation GDB.
