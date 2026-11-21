"""experiments — điều phối chạy toàn dataset, chấm điểm và tổng hợp báo cáo.

- run_experiment: lặp dataset, gọi agent.loop.run_one TUẦN TỰ, cộng dồn chi phí toàn cục.
- evaluate:       quét results/, dùng CÙNG detect_crash (agent.detect) để chấm.
- report:         tổng hợp tỷ lệ / chi phí / thời gian / số bước -> report.md.
- ablation:       so sánh có/không GDB.
"""
