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

        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            raise RuntimeError("Thiếu biến môi trường DEEPSEEK_API_KEY")

        llm_cfg = config.get("llm", {})
        self.client = OpenAI(
            api_key=api_key,
            base_url=llm_cfg.get("base_url", "https://api.deepseek.com/v1"),
        )
        self.model = llm_cfg.get("model", "deepseek-flash")
        self.temperature = llm_cfg.get("temperature", 0.4)
        self.max_tokens = llm_cfg.get("max_tokens", 4096)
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