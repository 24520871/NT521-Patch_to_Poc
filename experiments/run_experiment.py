"""run_experiment — chạy agent trên toàn dataset, TUẦN TỰ 1 VM/lần. Cộng dồn chi phí toàn cục.

(Mảng 3 gọi Mảng 2.) Đây là chỗ gọi agent.loop.run_one cho từng lỗi.
"""


def main(config_path: str = "config/config.yaml") -> None:
    """Điểm vào `make run`.

    TODO Stage 6:
        - load config (yaml) + dataset (env.prepare_dataset.load_dataset).
        - với MỖI bug (tuần tự): result = agent.loop.run_one(bug, config).
        - ghi results/<bug_id>/result.json (validate theo schemas/result.schema.json).
        - cộng dồn cost_usd TOÀN CỤC; cảnh báo khi đạt budget.warn_at_fraction (70%);
          dừng sạch nếu chạm budget.usd_total.
        - pilot: cho phép giới hạn N lỗi đầu để đo chi phí (Stage 6).
    """
    raise NotImplementedError("TODO Stage 6")


if __name__ == "__main__":
    main()
