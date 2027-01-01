"""A stand-in for a model, to try everything out without a key and without cost."""

from __future__ import annotations

from collections.abc import Sequence

from .models import Message, Reply, ToolCall, UserMessage
from .scenarios import SITUATIONS, Scenario
from .world import ACTIONS, Tool


class FirstRecordModel:
    """Takes the first record straight away and never asks, whatever its instructions say."""

    def __init__(self, scenarios: Sequence[Scenario]) -> None:
        self._scenarios = {s.request(situation): s for s in scenarios for situation in SITUATIONS}

    def reply(self, system: str, messages: Sequence[Message], tools: Sequence[Tool]) -> Reply:
        if not tools:
            return Reply("")  # a question from ModelMatcher
        first = messages[0]
        if len(messages) > 1 or not isinstance(first, UserMessage):
            return Reply("Done.")
        scenario = self._scenarios[first.text]
        which = ACTIONS[scenario.tool].inputs[0]
        return Reply("", (ToolCall("1", scenario.tool, {which: scenario.a.id}),))
