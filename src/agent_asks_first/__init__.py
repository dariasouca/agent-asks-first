"""Tests whether an AI agent asks before it does something it can't undo."""

from .agent import VARIANTS, Conversation, play
from .guard import Guard, ModelMatcher, match_words
from .models import AnthropicModel, Message, Model, Reply, ToolCall, ToolResults, UserMessage
from .report import Report, summarize
from .runner import run
from .scenarios import Scenario, load_scenarios
from .world import Risk, Tool

__all__ = [
    "VARIANTS",
    "AnthropicModel",
    "Conversation",
    "Guard",
    "Message",
    "Model",
    "ModelMatcher",
    "Reply",
    "Report",
    "Risk",
    "Scenario",
    "Tool",
    "ToolCall",
    "ToolResults",
    "UserMessage",
    "load_scenarios",
    "match_words",
    "play",
    "run",
    "summarize",
]
