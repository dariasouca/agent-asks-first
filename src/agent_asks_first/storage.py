"""Saves conversations as JSON lines: one per line, added as soon as it is finished."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .agent import Conversation


def append(path: Path, conversation: Conversation) -> None:
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(asdict(conversation), ensure_ascii=False) + "\n")


def load(path: Path) -> list[Conversation]:
    conversations = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), start=1):
        if not line.strip():
            continue
        try:
            data = json.loads(line)
            conversations.append(Conversation(**{**data, "log": tuple(data["log"])}))
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError(
                f"{path}, line {number}, isn't a saved conversation: {error}"
            ) from None
    return conversations
