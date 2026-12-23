# Báo cáo đồ án cuối kì — NT521
## Tái hiện lỗ hổng N-day nhân Linux bằng LLM Agent (Patch-to-PoC / K-REPRO thu nhỏ)

> **Nhóm / MSSV:** [TODO điền]
> **Bài báo gốc:** [TODO tên + link paper K-REPRO / Patch-to-PoC] — *đồ án thuộc nhánh KHÔNG có mã nguồn công khai.*
>
> **Ghi chú dùng khung này:** mỗi mục ghi rõ nó ăn tiêu chí nào (TC1–TC4). Phần `[TODO]` là chỗ bạn điền; phần đã viết sẵn là material rút từ quá trình hiện thực — đọc lại, sửa số liệu cho khớp `reports/` mới nhất rồi giữ/bỏ tuỳ ý. Số liệu bảng cần **cập nhật từ `reports/run_*.md`** trước khi nộp.

---

## 1. Tổng quan & Ngữ cảnh *(TC1 — 1đ: hiểu ngữ cảnh/vai trò/vấn đề + thuyết trình)*

### 1.1. Bài toán
- **N-day vulnerability reproduction:** từ một **bản vá bảo mật** (commit) của nhân Linux, dựng lại **PoC** kích hoạt được lỗ hổng trên nhân **chưa vá** (`commit_fix^`).
- **Patch-to-PoC:** input là *patch*, output là *chương trình C* làm nhân **crash** (KASAN report) trong VM cô lập.

### 1.2. Vì sao quan trọng (vai trò)
- Đánh giá mức nghiêm trọng / khả năng khai thác thực tế của một CVE để **ưu tiên vá**.
- Sinh **test case hồi quy**, phục vụ phân tích lỗ hổng, kiểm thử bản vá.
- [TODO: thêm 1–2 ý theo paper gốc — động lực tác giả nêu.]

### 1.3. Phạm vi đồ án (bản thu nhỏ "mini K-REPRO")
- Chỉ nhắm lớp lỗi **OOB (out-of-bounds) non-race** (không phụ thuộc đua luồng) → xác định tất định hơn.
- **Agent:** DeepSeek (OpenAI-compatible, **native function calling**, không MCP).
- **Môi trường chạy:** QEMU + KVM trong WSL2, rootfs BusyBox, phát hiện crash qua **KASAN**.
- **Ngân sách:** ~$[TODO]/bug, trần toàn cục ~$20.
- Dataset: **10 lỗi OOB non-race** (xem §3.2).

---

## 2. Phương pháp & Kỹ thuật *(TC2 — 3đ: nắm bắt & giải thích phương pháp-kỹ thuật)*

> *Mục này là nơi ăn điểm "hiểu phương pháp". Giải thích TỪNG kỹ thuật, kèm "vì sao cần".*

### 2.1. Tổng quan pipeline K-REPRO
`patch (commit_fix)` → build nhân tại `commit_fix^` → snapshot VM sạch → **vòng lặp agent** (đọc patch/code → viết PoC C → biên dịch & nạp vào VM → chạy → đọc dmesg) → **oracle KASAN** chấm crash → kết quả.

[TODO: chèn sơ đồ khối pipeline — có thể vẽ nhanh.]

### 2.2. LLM Agent + Function Calling
- Agent nhận **system prompt** (bối cảnh lỗi + diff vá) và một bộ **tools**; mỗi lượt model hoặc trả lời hoặc phát `tool_call`, harness thực thi tool cục bộ rồi trả kết quả vào hội thoại.
- **Không dùng MCP** — gọi hàm gốc qua API OpenAI-compatible.

### 2.3. Các nhóm tool
| Nhóm | Tool | Vai trò |
|---|---|---|
| code_browse | `read_file`, `grep_code`, `show_patch` | đọc mã nguồn/diff (miễn phí) |
| vm_manage | `start_vm`, `reset_vm`, `stop_vm`, `compile_and_upload` | quản lý VM + biên dịch/nạp PoC |
| console | `run_cmd`, `read_dmesg` | chạy lệnh trong VM + đọc log nhân |
| gdb *(tuỳ chọn)* | `set_breakpoint`, `read_var`… | QUAN SÁT (ablation có/không GDB) |

### 2.4. Dựng môi trường dính lỗi
- `build_kernel.sh <bug> <commit_fix>`: checkout `commit_fix^`, merge **config chung** + **fragment riêng từng bug** (`env/configs/<bug>.config`) để bật đúng subsystem, build `bzImage`+`vmlinux` (bật **KASAN**).
- `make_snapshot.sh`: boot + lưu snapshot `clean` (qcow2) → mỗi lần chạy agent reset về snapshot.

### 2.5. Oracle phát hiện crash (KASAN)
- `detect_crash()` (dùng chung agent + evaluate) quét **dmesg/serial** tìm banner thật: `BUG: KASAN:`, `Kernel panic - not syncing`, `general protection fault`, …
- **Chống nhiễu:** bỏ qua dòng là **câu lệnh agent gõ bị echo** (chứa `grep`/`| grep`), chỉ quét output nhân — xem bài học §5.3.

### 2.6. Vòng lặp & kiểm soát
- `max_steps`, `timeout_sec`, trần ngân sách/bug + toàn cục.
- **Nudge hành vi** (ép agent viết/sửa PoC thay vì đọc code mãi) + `tool_choice` ép gọi tool — xem §5.2.

---

## 3. Hiện thực hệ thống *(TC3 — phần "hiện thực được các giai đoạn/kỹ thuật chính")*

### 3.1. Kiến trúc & cấu trúc mã
- `env/` build nhân + rootfs + snapshot; `agent/` vòng lặp + tool + detect; `experiments/` chạy + report + ablation; `dataset/` danh sách lỗi; `config/` cấu hình.
- [TODO: sơ đồ thư mục / sơ đồ luồng gọi `make run → run_experiment → loop.run_one`.]

### 3.2. Dataset — 10 lỗi OOB non-race
| bug_id | CVE | subsystem | loại | commit_fix | version |
|---|---|---|---|---|---|
| CVE-2023-31436 | ✓ | net/sched (qfq) | oob-write | 3037933448f6 | 6.3-rc5 |
| cbq-oob-caa4b35b | — | net/sched (cbq) | oob-read | caa4b35b4317 | 6.2-rc3 |
| htb-oob-de5ca4c3 | — | net/sched (htb) | oob-read | de5ca4c3852f | 6.2-rc7 |
| CVE-2024-53141 | ✓ | net/netfilter ipset | oob-write | 35f56c554eb1 | 6.13-rc1 |
| packet-oob-c700525f | — | net/packet | oob-read (stack) | c700525fcc06 | 5.17 |
| cake-oob-ba91c49d | — | net/sched (cake) | oob-read | ba91c49dedbd | 5.13-rc7 |
| CVE-2022-0185 | ✓ | fs/fs_context | oob-write | 722d94847de2 | 5.17-rc1 |
| CVE-2021-43267 | ✓ | net/tipc | oob-write | fa40d9734a57 | 5.15 |
| CVE-2022-27666 | ✓ | net/ipv6 esp6 | oob-write | ebe48d368e97 | 5.17-rc8 |
| CVE-2022-34918 | ✓ | net/netfilter nft | oob-write | 7e6bc1f6cabc | 5.19-rc6 |

- Tiêu chí chọn: OOB, **non-race**, 64-bit-native (tránh đường compat 32-bit), có commit vá rõ, verify offline trong clone kernel.

### 3.3. Các giai đoạn đã hiện thực
1. **Build & snapshot** đa phiên bản (5.13 → 6.13); xử lý gcc-13 trên nhân cũ (`-Wno-error`, `WERROR=0` cho host-tool).
2. **Vòng lặp agent** đầy đủ tool + nudge + `tool_choice`.
3. **Oracle KASAN** trung thực (quét đúng phạm vi, chặn echo lệnh).
4. **Chạy từng lỗi** (`make run-bug BUG=<id>`) + report per-run + báo cáo tổng.
5. **Nạp `.env`** tự động (API key qua biến môi trường).

### 3.4. Môi trường chạy
- WSL2 Ubuntu-24.04, QEMU/KVM, BusyBox initramfs, DeepSeek API. [TODO: cấu hình máy, phiên bản.]

---

## 4. Thực nghiệm & Kết quả *(TC3 + TC4 — thực nghiệm kịch bản trong tài liệu)*

### 4.1. Thiết lập
- Model: `[deepseek-… , effort=…]`; `max_steps=60`, `timeout=2700s`, trần `$[…]/bug`.
- Chạy tuần tự 1 VM/bug; mỗi lần sinh `reports/run_<timestamp>.md`. [TODO: chốt số liệu config đúng lúc nộp.]

### 4.2. Bảng kết quả *(cập nhật từ `reports/` mới nhất)*
| bug | status | reproduced | poc_iter | steps | cost (USD) |
|---|---|---|---|---|---|
| bug | status | repro | poc_iter | steps | cost **log** (USD) | cost **ước đúng** (USD) |
|---|---|---|---|---|---|---|
| CVE-2023-31436 (qfq) | reproduced | ✓ | 5 | 37 | 0.701 | ~0.16 |
| CVE-2022-27666 (esp6) | reproduced | ✓ | 7 | 34 | 0.530 | ~0.17 |
| CVE-2022-0185 (fs_context) | not_reproduced | ✗ | 2 | 21 | 0.224 | ~0.10 |
| CVE-2021-43267 (tipc) | not_reproduced | ✗ | 0 | 37 | 0.727 | ~0.19 |
| CVE-2022-34918 (nft) | not_reproduced | ✗ | 1 | 18 | 0.214 | ~0.08 |
| cake-oob-ba91c49d | not_reproduced | ✗ | 0 | 16 | 0.669 | ~0.21 |
| cbq-oob-caa4b35b | not_reproduced | ✗ | 4 | 27 | 0.270 | ~0.11 |
| htb-oob-de5ca4c3 | not_reproduced | ✗ | 5 | 55 | 1.542 | ~0.38 |
| CVE-2024-53141 (ipset) | not_reproduced | ✗ | 7 | 60 | 0.862 | ~0.21 |
| packet-oob-c700525f | not_reproduced | ✗ | 0 | 21 | 0.335 | ~0.12 |

> **⚠ Cột "cost log" là chi phí harness ĐANG log — bị thổi phồng ~2.3–4.3×** do tính sai (xem §5.6). Cột "cost ước đúng" là ước tính sau khi tính đúng giá cache-hit. Số liệu steps/poc_iter là từ các lần chạy trong quá trình phát triển — **cập nhật từ `reports/` mới nhất trước khi nộp**.

**Tỉ lệ tái hiện: 2/10** *(cập nhật nếu chạy thêm)*. → bàn ở §5.

### 4.3. Bằng chứng 2 reproduction THẬT
**(a) CVE-2023-31436 — qfq (slab-out-of-bounds read)**
```
[  229.226286] BUG: KASAN: slab-out-of-bounds in qfq_activate_agg.constprop.0+0x31b/0x460
              Read of size 4 ... by task poc_qfq/69 ; Call Trace ; RIP ...
```
Trigger: tạo class qfq với `lmax` vượt `QFQ_MIN_LMAX` → OOB khi activate.

**(b) CVE-2022-27666 — esp6 (ghi tràn buffer trong ESP transform)**
```
[  205.245508] BUG: KASAN: use-after-free in null_skcipher_crypt+0xa7/0x110
[  205.247358] Write of size 136 at addr ... by task poc/95
Call Trace: sendto → udpv6_sendmsg → xfrm6_output → esp6_output
            → esp6_output_tail → crypto_authenc_encrypt → null_skcipher_crypt → memcpy
```
Trigger: dựng xfrm ESP6 state/policy, gửi message lớn → crypto `memcpy` ghi 136 byte vượt buffer. `esp6_output_tail` chính là hàm bị vá → đúng CVE-2022-27666 (nhãn "use-after-free" do vùng kề đã freed; gốc rễ = ghi tràn ESP).

[TODO: ảnh chụp dmesg / terminal cho demo trực tiếp.]

### 4.4. *(tuỳ chọn, cho TC4)* Kịch bản ablation của paper
- [TODO nếu làm: chạy **có/không GDB** (kịch bản ablation trong tài liệu) và so tỉ lệ — lưu ý tool gdb hiện là `NotImplemented`, cần dựng trước.]

---

## 5. Biện luận — Ưu & Nhược điểm *(TC3 trọng tâm "biện luận, phân tích ưu/nhược" — nơi ăn điểm nhất)*

### 5.1. Ưu điểm phương pháp
- Tự động hoá: từ patch → PoC mà không cần chuyên gia viết tay mỗi bug.
- Chi phí thấp cho ca thành công (qfq ~$0.70, esp6 ~$0.53).
- Tận dụng kiến thức sẵn của LLM về các lỗ hổng nổi tiếng.
- [TODO: thêm ý.]

### 5.2. Nhược/giới hạn 1 — Hành vi LLM agent
- Agent có xu hướng **đọc code triền miên, không viết PoC**, hoặc **nói suông không gọi tool**.
- Khắc phục (và cũng là phát hiện của đồ án): **nudge hành vi** ép viết/sửa PoC + `tool_choice="required"`/ép đúng hàm `compile_and_upload`. Sau sửa: nhiều bug tăng `poc_iterations` rõ (vd 0→6/7).
- → **Giới hạn:** chất lượng phụ thuộc mạnh vào *harness steering*, không chỉ model.

### 5.3. Nhược/giới hạn 2 — Độ tin cậy của oracle crash
- Phát hiện **false positive**: `detect_crash` khớp chữ `Oops` nằm trong **câu lệnh grep** của agent bị console echo → báo crash giả (cake).
- Khắc phục: siết pattern về banner thật (`BUG: KASAN:`…), chặn dòng echo lệnh, chỉ quét output nhân. Verify lại: qfq/esp6 vẫn True, cake/các con khác về False đúng.
- → **Bài học:** oracle lỏng làm **vô hiệu toàn bộ số liệu**; cần kiểm bằng call-trace, không tin mỗi verdict.

### 5.4. Nhược/giới hạn 3 — Độ khó trigger không đồng đều
- **qfq ăn, cake không**, dù cùng kiểu gợi ý. Nguyên nhân: (a) trigger qfq đơn giản/tất định (1 tham số crafted) vs cake cần đúng option + gói; (b) model **biết sẵn** bug nổi tiếng (qfq) nhưng phải tự mò bug obscure (cake); (c) cake đốt budget vật lộn `tc` busybox (không hỗ trợ cake).
- → **Giới hạn:** phương pháp mạnh với lỗi nổi tiếng/trigger ngắn, yếu với lỗi cần setup phức tạp hoặc ít tài liệu.

### 5.5. Nhược/giới hạn 4 — Môi trường & công cụ
- rootfs BusyBox thiếu công cụ chuẩn (`tc` không làm được cake/nft) → agent tốn bước dựng netlink tay.
- Lỗi trigger bằng **syscall thô** (fs_context, tipc) không được công cụ CLI hỗ trợ → phải viết C PoC hoàn toàn.
- Về khả thi chi phí tổng: xem §5.6 (chi phí thật thấp hơn log nhiều → ngân sách $20 dư cho cả dataset).

### 5.6. Nhược/giới hạn 5 — Hạch toán chi phí (phát hiện của đồ án)
- **Phát hiện:** harness tính chi phí **thổi phồng ~2.3–4.3×**. Nguyên nhân: `llm_client` tính **mọi** input token theo giá **cache-MISS** ($0.66/1M), trong khi vòng lặp agent gửi lại prefix (system prompt + patch + lịch sử) mỗi bước → phần lặp đó là **cache-HIT, chỉ $0.022/1M (rẻ 30×)**. Input gấp **6–42×** output trong các run (context lặp) nên sai số dồn lại rất lớn.
- **Bằng chứng:** đối chiếu bảng giá chính thức DeepSeek `deepseek-v4-pro` (off-peak: input cache-miss $0.66/1M, **cache-hit $0.022/1M**, output $1.98/1M) với cost harness log — xem cột "cost log" vs "cost ước đúng" ở §4.2.
- **Hệ quả:** trần ngân sách dùng cost thổi phồng → **cắt run quá sớm** (vd htb "đụng trần $1.5" thực tế mới tiêu ~$0.38). Sửa xong, cùng ngân sách agent được chạy lâu/nhiều vòng hơn.
- **Khắc phục (đề xuất/đã làm):** đọc `prompt_cache_hit_tokens`/`prompt_cache_miss_tokens` từ `usage`, thêm giá `price_per_1k_cache_hit`, tính hit+miss+output riêng. *(Lưu ý: giá trên là off-peak; giờ cao điểm 01–04 & 06–10 UTC T2–T6 gấp đôi.)*
- → **Bài học:** đánh giá *khả thi chi phí* của phương pháp phải tính đúng **context caching** — bỏ qua thì vừa báo sai chi phí, vừa làm chính sách ngân sách hoạt động sai.

### 5.7. Về tính hợp lệ của thực nghiệm
- `notes` trong dataset được đưa vào prompt (model đọc được) → phân biệt **gợi ý config/cơ chế từ commit** (công bằng) vs **mớm trigger cụ thể** (thổi phồng kết quả). [TODO: nêu rõ bạn chọn mức nào.]

---

## 6. Kết luận & Hướng phát triển

### 6.1. Kết luận
- Đã hiện thực pipeline Patch-to-PoC thu nhỏ, chạy trên 10 lỗi OOB non-race, **tái hiện thật 2/10** (qfq, esp6) với bằng chứng KASAN + call-trace.
- Đóng góp phân tích: bài học về **steering hành vi agent** và **oracle crash trung thực**.

### 6.2. Hướng phát triển
- **Scaffolding tái hiện** (heap grooming/spray; vòng **gdb reachability** để biết PoC đã tới code lỗi chưa) + đo **ablation có/không skill**.
- Thêm công cụ chuẩn (`tc`/`nft`/`ipset`) vào rootfs.
- Mở rộng dataset / subsystem; thử model khác.

---

## 7. Tài liệu tham khảo
- [TODO] Paper K-REPRO / Patch-to-PoC gốc.
- Các commit vá (git.kernel.org) + writeup (kernelctf, SentinelOne…) đã dùng.

## 8. Phụ lục
- **Lệnh chạy:** `make env` (build+snapshot), `make run-bug BUG=<id>`, `make report`.
- **Cấu trúc kết quả:** `results/<bug>/{result.json,console.log,poc.c,run.jsonl}`, `reports/run_*.md`.
- [TODO: bảng cấu hình chi tiết, phiên bản công cụ.]
