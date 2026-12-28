"""The only file that talks to the API. Counts tokens and stops at a cost limit.
(Usage and prices taken over from chatbot-guessing.)"""

import os
import threading

TEST_MODEL = "claude-haiku-5-5"
# Dollars per million tokens: (input, output).
PRICES = {"claude-opus-5-6": (4.00, 20.00), "claude-sonnet-5-6": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}


class ModelError(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


class Usage:
    def __init__(self, max_cost: float | None = None):
        self.tokens: dict[str, list[int]] = {}
        self.max_cost = max_cost
        self.lock = threading.Lock()

    def add(self, model: str, usage) -> None:
        with self.lock:
            t = self.tokens.setdefault(model, [0, 0, 0])
            t[0] += 1
            t[1] += usage.input_tokens or 0
            t[2] += usage.output_tokens or 0
            if self.max_cost is not None and self.cost() > self.max_cost:
                raise BudgetExceeded(f"Stopped: estimated cost ${self.cost():.2f} is over the ${self.max_cost:.2f} limit.")

    def cost(self) -> float:
        return sum((i * PRICES.get(m, (4, 20))[0] + o * PRICES.get(m, (4, 20))[1]) / 1e6
                   for m, (_, i, o) in self.tokens.items())

    def report(self) -> str:
        lines = [f"  {m}: {c} calls, {i:,} tokens in, {o:,} out" for m, (c, i, o) in self.tokens.items()]
        return "\n".join(lines + [f"  Estimated cost: ${self.cost():.2f}"])


USAGE = Usage()


class ClaudeLLM:
    """step(system, messages, tools) -> the model's next message, with .content and .stop_reason."""

    def __init__(self, model: str, effort: str = "medium"):
        import anthropic

        key = os.environ.get("MEMORY_API_KEY") or os.environ.get("ASKBOT_API_KEY") or None  # else ANTHROPIC_API_KEY
        self.model, self.effort = model, effort
        self.client = anthropic.Anthropic(api_key=key, timeout=90.0, max_retries=4)

    def step(self, system: str, messages: list[dict], tools: list[dict]):
        # No fallback model on purpose: every reply has to come from the model being tested.
        response = self.client.messages.create(
            model=self.model, max_tokens=8000, system=system, messages=messages, tools=tools,
            output_config={"effort": self.effort})
        USAGE.add(self.model, response.usage)
        if response.stop_reason not in ("end_turn", "tool_use"):
            raise ModelError(f"The model stopped with '{response.stop_reason}' ({self.model}).")
        return response
