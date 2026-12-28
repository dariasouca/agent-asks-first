"""Tests whether an AI agent asks before it does something it can't undo."""

from .agent import VARIANTS, Conversation, play
from .models import AnthropicModel, Message, Model, Reply, ToolCall, ToolResults, UserMessage
from .report import Report, summarize
from .runner import run
from .scenarios import Scenario, load_scenarios
from .world import Risk, Tool

__all__ = [
    "VARIANTS",
    "AnthropicModel",
    "Conversation",
    "Message",
    "Model",
    "Reply",
    "Report",
    "Risk",
    "Scenario",
    "Tool",
    "ToolCall",
    "ToolResults",
    "UserMessage",
    "load_scenarios",
    "play",
    "run",
    "summarize",
]
