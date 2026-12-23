import os
from dataclasses import dataclass


@dataclass
class Usage:
    """Cộng dồn token + chi phí để chặn theo ngân sách."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hit_tokens: int = 0
    cost_usd: float = 0.0

    def add(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        price_prompt_1k: float,
        price_completion_1k: float,
        cache_hit_tokens: int = 0,
        price_cache_hit_1k: float = 0.0,
    ) -> float:
        """Cộng usage của một lượt gọi, trả về chi phí lượt đó.

        price_prompt_1k là giá input CACHE-MISS. Trong vòng lặp agent, phần prefix
        lặp lại (system prompt + patch + lịch sử) được gửi lại mỗi bước là CACHE-HIT,
        rẻ hơn ~30x -> tính RIÊNG: miss×giá_miss + hit×giá_hit + output×giá_out.
        (Bỏ qua cache-hit, tính tất theo miss, làm cost thổi phồng 2-4x trong agent
        nhiều bước — input thường gấp hàng chục lần output.)
        """
        p_tok = prompt_tokens or 0
        c_tok = completion_tokens or 0
        hit = min(cache_hit_tokens or 0, p_tok)
        miss = p_tok - hit
        call_cost = (
            (miss / 1000.0) * price_prompt_1k
            + (hit / 1000.0) * price_cache_hit_1k
            + (c_tok / 1000.0) * price_completion_1k
        )
        self.prompt_tokens += p_tok
        self.completion_tokens += c_tok
        self.cache_hit_tokens += hit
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
        # Giá input CACHE-HIT (DeepSeek rẻ ~30x so với miss). Thiếu -> dùng giá miss
        # (giữ hành vi cũ, không giảm) để không vô tình tính thiếu.
        self.price_per_1k_cache_hit = float(
            llm_cfg.get("price_per_1k_cache_hit", self.price_per_1k_prompt)
        )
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
        # DeepSeek trả prompt_cache_hit_tokens/prompt_cache_miss_tokens; fallback
        # prompt_tokens_details.cached_tokens (định dạng OpenAI mới).
        cache_hit = getattr(usage, "prompt_cache_hit_tokens", None)
        if cache_hit is None:
            details = getattr(usage, "prompt_tokens_details", None)
            cache_hit = getattr(details, "cached_tokens", 0) if details else 0

        self.usage.add(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            price_prompt_1k=self.price_per_1k_prompt,
            price_completion_1k=self.price_per_1k_completion,
            cache_hit_tokens=cache_hit or 0,
            price_cache_hit_1k=self.price_per_1k_cache_hit,
        )
        return resp.choices[0].message

    def estimate_cost(self) -> float:
        """Trả tổng chi phí USD đã tiêu (self.usage.cost_usd)."""
        return self.usage.cost_usd