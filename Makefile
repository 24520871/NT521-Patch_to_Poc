# K-REPRO — Makefile (skeleton). Các target hiện CHỈ nhắc việc, chưa chạy logic thật.
# Chạy trong WSL2 (Linux), không chạy trên PowerShell/Windows.

.PHONY: help setup doctor env run run-bug eval report ablation pack unpack clean

help:
	@echo "K-REPRO targets:"
	@echo "  make setup     - (Stage 0) cai goi + venv + config, roi chay doctor"
	@echo "  make doctor    - (Stage 0) kiem moi truong da san sang chua (read-only)"
	@echo "  make env       - (Mang 1) build nhan + rootfs + snapshot + chuan bi dataset"
	@echo "                   (BO QUA bug da co snapshot 'clean'; FORCE=1 de build lai)"
	@echo "  make pack      - (Mang 1) dong goi env/build/ -> krepro-infra.tar.gz de ship"
	@echo "  make unpack T=<file.tar.gz> - (may nhan) bung ha tang + kiem khop dataset"
	@echo "  make run       - (Mang 3->2) chay agent toan dataset, TUAN TU 1 VM/lan"
	@echo "  make run-bug BUG=<id>[,<id>] - chay RIENG 1 vai loi (FORCE=1 chay lai bug da xong)"
	@echo "  make eval      - cham crash (detect_crash dung chung) tren results/"
	@echo "  make report    - tong hop ty le / chi phi / thoi gian / so buoc -> report.md"
	@echo "  make ablation  - so sanh co/khong GDB"

# ----- Stage 0: moi truong WSL2 ---------------------------------------------
setup:
	bash env/setup_stage0.sh

# Doctor chay read-only; uu tien python cua venv neu co de kiem ca requirements.
doctor:
	@if [ -x .venv/bin/python ]; then .venv/bin/python env/doctor.py; \
	else python3 env/doctor.py; fi

# ----- Stage 5: build nhan + rootfs + snapshot (Nguoi 1) --------------------
# Python cua venv neu co (de prepare_dataset dung dung moi truong).
PY := $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)
DATASET := ./dataset/dataset.csv

env:
	@echo "[env] 1/3 validate dataset"
	@$(PY) env/prepare_dataset.py $(DATASET)
	@echo "[env] 2/3 build rootfs chung"
	@bash env/build_rootfs.sh
	@echo "[env] 3/3 build nhan + snapshot cho tung bug (tuan tu)"
	@# Recipe chay bang /bin/sh (dash): KHONG dung $$'\t' (bashism -> IFS thanh '$$','\','t').
	@# Loi o buoc nao thi dung ngay (|| exit 1), khong tao snapshot tu bzImage cu.
	@pairs="$$($(PY) env/prepare_dataset.py --pairs $(DATASET))" || exit 1; \
	tab="$$(printf '\t')"; \
	printf '%s\n' "$$pairs" | while IFS="$$tab" read -r bug sha; do \
		[ -n "$$bug" ] || continue; \
		if [ -z "$(FORCE)" ] && qemu-img snapshot -l "env/build/snapshots/$$bug.qcow2" 2>/dev/null | grep -qw clean; then \
			echo "[env]  BO QUA $$bug (da co snapshot 'clean'; FORCE=1 de build lai)"; \
			continue; \
		fi; \
		echo "[env]  -> $$bug ($$sha)"; \
		bash env/build_kernel.sh "$$bug" "$$sha" || exit 1; \
		bash env/make_snapshot.sh "$$bug" || exit 1; \
	done
	@echo "[env] XONG. (dataset rong thi buoc 3/3 khong build gi)"

pack:
	bash env/pack_infra.sh

unpack:
	@test -n "$(T)" || { echo "Dung: make unpack T=<file.tar.gz>"; exit 1; }
	bash env/unpack_infra.sh "$(T)"

# run: chay toan dataset tuan tu. LIMIT=N pilot N loi dau. FORCE=1 chay lai ca bug da xong.
# Mac dinh BO QUA bug da co ket qua hop le (khong chay trung); moi lan chay sinh them
# reports/run_<timestamp>.md rieng. `make report` dung report TONG (moi bug).
run:
	$(PY) -m experiments.run_experiment --config config/config.yaml $(if $(LIMIT),--limit $(LIMIT),) $(if $(FORCE),--force,)

# run-bug: chay RIENG 1 (hoac vai) loi cho nhanh, khoi doi ca dataset tuan tu.
# BUG=<bug_id>[,<bug_id>...] bat buoc. FORCE=1 de chay lai ca bug da co ket qua hop le.
run-bug:
	@test -n "$(BUG)" || { echo "Dung: make run-bug BUG=<bug_id>[,<id>...] [FORCE=1]"; exit 1; }
	$(PY) -m experiments.run_experiment --config config/config.yaml --bug $(BUG) $(if $(FORCE),--force,)

eval:
	$(PY) -m experiments.evaluate --results results/

report:
	$(PY) -m experiments.report --results results/ --out report.md --dataset $(DATASET)

ablation:
	@echo "TODO Stage 8: python -m experiments.ablation --results results/"

clean:
	@echo "TODO: don dep file tam (KHONG xoa results/ neu chua sao luu)"
