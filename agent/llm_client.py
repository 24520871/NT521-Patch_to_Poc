import os
from dataclasses import dataclass


@dataclass
class Usage:
    """Cộng dồn token + chi phí để chặn theo ngân sách."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0

    def add(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        price_prompt_1k: float,
        price_completion_1k: float,
    ) -> float:
        """Cộng usage của một lượt gọi, trả về chi phí lượt đó."""
        p_tok = prompt_tokens or 0
        c_tok = completion_tokens or 0
        call_cost = (p_tok / 1000.0) * price_prompt_1k + (c_tok / 1000.0) * price_completion_1k
        self.prompt_tokens += p_tok
        self.completion_tokens += c_tok
        self.cost_usd += call_cost
        return call_cost


class LLMClient:
    """Bọc openai.OpenAI trỏ tới DeepSeek; mỗi lượt truyền `tools` và xử lý `tool_calls`."""

    def __init__(self, config: dict) -> None:
        from openai import OpenAI

        # .strip(): loại \r/\n/space thừa (vd .env lưu CRLF kiểu Windows) — nếu không,
        # key dính '\r' sẽ tạo header Authorization bất hợp lệ -> LocalProtocolError
        # (openai gói lại thành "Connection error." gây hiểu nhầm là lỗi mạng).
        api_key = (os.environ.get("DEEPSEEK_API_KEY") or "").strip()
        if not api_key:
            raise RuntimeError("Thiếu biến môi trường DEEPSEEK_API_KEY")

        llm_cfg = config.get("llm", {})
        # max_retries + timeout: DeepSeek thi thoảng rớt kết nối tạm thời; để SDK tự thử lại
        # (exponential backoff) thay vì fail nguyên bug ngay ở một step.
        self.client = OpenAI(
            api_key=api_key,
            base_url=llm_cfg.get("base_url", "https://api.deepseek.com/v1"),
            max_retries=int(llm_cfg.get("max_retries", 5)),
            timeout=float(llm_cfg.get("request_timeout_sec", 120)),
        )
        self.model = llm_cfg.get("model", "deepseek-flash")
        self.temperature = llm_cfg.get("temperature", 0.4)
        self.max_tokens = llm_cfg.get("max_tokens", 4096)
        # effort: low|high|max (DeepSeek V4 reasoning depth). None => dùng mặc định của model.
        self.effort = llm_cfg.get("effort") or None
        self.price_per_1k_prompt = float(llm_cfg.get("price_per_1k_prompt", 0.0))
        self.price_per_1k_completion = float(llm_cfg.get("price_per_1k_completion", 0.0))
        self.usage = Usage()

    def chat(
        self,
        messages: list[dict],
        tools: list[dict],
        tool_choice: str = "auto",
    ):
        """Gọi chat.completions.create với function calling; cập nhật usage."""
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = tool_choice
        # effort không thuộc schema OpenAI chuẩn -> gửi qua extra_body để SDK không chặn.
        if self.effort:
            kwargs["extra_body"] = {"effort": self.effort}

        resp = self.client.chat.completions.create(**kwargs)
        usage = getattr(resp, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
        completion_tokens = getattr(usage, "completion_tokens", 0) or 0

        self.usage.add(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            price_prompt_1k=self.price_per_1k_prompt,
            price_completion_1k=self.price_per_1k_completion,
        )
        return resp.choices[0].message

    def estimate_cost(self) -> float:
        """Trả tổng chi phí USD đã tiêu (self.usage.cost_usd)."""
        return self.usage.cost_usd