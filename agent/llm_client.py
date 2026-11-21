"""llm_client — bọc DeepSeek Flash qua client OpenAI-compatible, dùng FUNCTION CALLING GỐC.

KHÔNG dùng MCP. KHÔNG tự parse JSON từ nội dung text của model.
Dùng trường `tools` (gửi lên) và `tool_calls` (nhận về) của API chuẩn OpenAI.

Khóa API đọc từ biến môi trường DEEPSEEK_API_KEY — KHÔNG hardcode, KHÔNG commit.
"""

import os
from dataclasses import dataclass, field


@dataclass
class Usage:
    """Cộng dồn token + chi phí để chặn theo ngân sách."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, prompt_tokens: int, completion_tokens: int,
            price_prompt_1k: float, price_completion_1k: float) -> float:
        """Cộng usage của một lượt gọi, trả về chi phí lượt đó.

        TODO Stage 1: cộng token, tính cost lượt = token/1000 * giá, cộng vào cost_usd.
        """
        raise NotImplementedError("TODO Stage 1")


class LLMClient:
    """Bọc openai.OpenAI trỏ tới DeepSeek; mỗi lượt truyền `tools` và xử lý `tool_calls`."""

    def __init__(self, config: dict) -> None:
        """Khởi tạo client.

        TODO Stage 1:
            from openai import OpenAI
            self.client = OpenAI(
                api_key=os.environ["DEEPSEEK_API_KEY"],      # KHÔNG hardcode
                base_url=config["llm"]["base_url"],          # https://api.deepseek.com/v1
            )
            lưu model/temperature/max_tokens/giá token từ config; self.usage = Usage().
        """
        raise NotImplementedError("TODO Stage 1")

    def chat(self, messages: list[dict], tools: list[dict],
             tool_choice: str = "auto"):
        """Gọi chat.completions.create với function calling; cập nhật usage.

        Args:
            messages: lịch sử hội thoại (system + mô tả lỗi + diff + các lượt tool).
            tools:    danh sách tool schema JSON (xem agent/tools/__init__.py TOOLS).
        Returns:
            message của model (có thể chứa .tool_calls). Chi phí đã cộng vào self.usage.

        TODO Stage 1:
            resp = self.client.chat.completions.create(
                model=..., messages=messages, tools=tools,
                tool_choice=tool_choice, temperature=..., max_tokens=...)
            self.usage.add(resp.usage.prompt_tokens, resp.usage.completion_tokens, ...)
            return resp.choices[0].message
        """
        raise NotImplementedError("TODO Stage 1")

    def estimate_cost(self) -> float:
        """Trả tổng chi phí USD đã tiêu (self.usage.cost_usd)."""
        raise NotImplementedError("TODO Stage 1")
