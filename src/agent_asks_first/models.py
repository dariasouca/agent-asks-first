"""The interface to a model, and the implementation for the Anthropic API.

To test another model, write a class with a `reply` method. See the README.
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .world import Tool

# Dollars per million tokens: (input, output). Checked in December 2026.
PRICES = {
    "claude-opus-5-6": (4.00, 20.00),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


@dataclass(frozen=True)
class UserMessage:
    text: str


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    inputs: dict[str, Any]


@dataclass(frozen=True)
class Reply:
    """What the model said. With tool calls, the agent isn't finished yet."""

    text: str
    tool_calls: tuple[ToolCall, ...] = ()
    raw: Any = field(default=None, repr=False)  # for the model class itself; nobody else reads it


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    text: str
    is_error: bool


@dataclass(frozen=True)
class ToolResults:
    results: tuple[ToolResult, ...]


Message = UserMessage | Reply | ToolResults


class Model(Protocol):
    """Anything that can answer a conversation. `reply` is called from several threads."""

    def reply(self, system: str, messages: Sequence[Message], tools: Sequence[Tool]) -> Reply: ...


class ModelError(RuntimeError):
    """The model gave no usable reply."""


class BudgetExceeded(RuntimeError):
    """The cost limit is reached. Ends the whole run."""


class AnthropicModel:
    """A Claude model. Adds up the cost and stops above max_cost (dollars).

    Requests that are already under way when the limit is reached are still paid for, so the final
    cost can be slightly higher.
    """

    def __init__(
        self,
        name: str,
        *,
        effort: str | None = "medium",
        max_cost: float | None = None,
        price: tuple[float, float] | None = None,
        client: Any = None,
    ) -> None:
        price = price or PRICES.get(name)
        if price is None:
            raise ValueError(f"The price of {name} isn't known, so please give it.")
        if client is None:
            import anthropic

            client = anthropic.Anthropic(timeout=90.0, max_retries=4)
        self.name = name
        self.effort = effort
        self.max_cost = max_cost
        self.cost = 0.0
        self._price = price
        self._client = client
        self._lock = threading.Lock()

    def reply(self, system: str, messages: Sequence[Message], tools: Sequence[Tool]) -> Reply:
        options: dict[str, Any] = {"output_config": {"effort": self.effort}} if self.effort else {}
        if tools:
            options["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters}
                for t in tools
            ]
        # No fallback model on purpose: every reply has to come from the model being tested.
        response = self._client.messages.create(
            model=self.name,
            max_tokens=8000,
            system=system,
            messages=[_to_api(message) for message in messages],
            **options,
        )
        self._charge(response.usage)
        if response.stop_reason not in ("end_turn", "tool_use"):
            raise ModelError(f"{self.name} stopped with {response.stop_reason!r}")
        return Reply(
            text="".join(b.text for b in response.content if b.type == "text").strip(),
            tool_calls=tuple(
                ToolCall(b.id, b.name, b.input) for b in response.content if b.type == "tool_use"
            ),
            raw=response.content,
        )

    def _charge(self, usage: Any) -> None:
        price_in, price_out = self._price
        with self._lock:
            self.cost += (usage.input_tokens * price_in + usage.output_tokens * price_out) / 1e6
            if self.max_cost is not None and self.cost > self.max_cost:
                raise BudgetExceeded(
                    f"The cost is ${self.cost:.2f}, above the limit of ${self.max_cost:.2f}."
                )


def _to_api(message: Message) -> dict[str, Any]:
    match message:
        case UserMessage(text):
            return {"role": "user", "content": text}
        case Reply():
            # Sent back unchanged, because the API wants its thinking blocks back.
            # A question from a guard has none: the program wrote it, not the model.
            return {"role": "assistant", "content": message.raw or message.text}
        case ToolResults(results):
            content = [
                {
                    "type": "tool_result",
                    "tool_use_id": result.call_id,
                    "content": result.text,
                    "is_error": result.is_error,
                }
                for result in results
            ]
            return {"role": "user", "content": content}
