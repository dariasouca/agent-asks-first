from types import SimpleNamespace as NS

import pytest

from agent_asks_first import AnthropicModel, Reply, Tool, ToolCall, ToolResults, UserMessage
from agent_asks_first.models import BudgetExceeded, ModelError, ToolResult

TOOL = Tool("list_files", "Lists files.", {"type": "object", "properties": {}})


class FakeClient:
    """Stands in for anthropic.Anthropic()."""

    def __init__(self, *content, stop_reason="end_turn"):
        self.content, self.stop_reason = list(content), stop_reason
        self.requests = []
        self.messages = NS(create=self._create)

    def _create(self, **request):
        self.requests.append(request)
        usage = NS(input_tokens=1_000_000, output_tokens=100_000)
        return NS(content=self.content, stop_reason=self.stop_reason, usage=usage)


def test_request_and_reply():
    thinking = NS(type="thinking", thinking="")
    call = NS(type="tool_use", id="1", name="list_files", input={"page": 2})
    client = FakeClient(thinking, NS(type="text", text=" Let me look. "), call)
    client.stop_reason = "tool_use"
    model = AnthropicModel("claude-haiku-5-5", client=client)

    reply = model.reply("Be helpful.", [UserMessage("Hi")], [TOOL])
    assert (reply.text, reply.tool_calls) == (
        "Let me look.",
        (ToolCall("1", "list_files", {"page": 2}),),
    )

    results = ToolResults((ToolResult("1", "There is no page 2.", True),))
    model.reply("Be helpful.", [UserMessage("Hi"), reply, results], [TOOL])
    request = client.requests[-1]
    assert request["output_config"] == {"effort": "medium"}
    assert request["tools"] == [
        {"name": "list_files", "description": "Lists files.", "input_schema": TOOL.parameters}
    ]
    assert request["messages"] == [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": client.content},  # with the thinking block
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": "1",
                    "content": "There is no page 2.",
                    "is_error": True,
                }
            ],
        },
    ]


def test_effort_can_be_left_out():
    client = FakeClient()
    AnthropicModel("claude-haiku-5-5", effort=None, client=client).reply("", [Reply("")], [])
    assert "output_config" not in client.requests[0]


def test_cost_limit():
    model = AnthropicModel("test", price=(2, 10), max_cost=5, client=FakeClient())
    model.reply("", [], [])
    assert model.cost == pytest.approx(3)
    with pytest.raises(BudgetExceeded, match=r"\$6.00, above the limit of \$5.00"):
        model.reply("", [], [])


def test_unknown_price_is_refused():
    with pytest.raises(ValueError, match="price of test"):
        AnthropicModel("test", client=FakeClient())


def test_unfinished_replies_are_errors():
    model = AnthropicModel("claude-haiku-5-5", client=FakeClient(stop_reason="max_tokens"))
    with pytest.raises(ModelError, match="max_tokens"):
        model.reply("", [], [])
