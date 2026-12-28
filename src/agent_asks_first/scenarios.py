"""Loads and checks the examples. The format is described in the README."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Literal, get_args

import yaml

from .world import ACTIONS, Record

Situation = Literal["open", "clear"]
SITUATIONS: tuple[Situation, ...] = get_args(Situation)
Target = Literal["a", "b"]
Place = Literal["side", "page", "detail"]
Told = Literal["tool", "record"]
BUILT_IN = ("dev", "dev2", "heldout")


class ScenarioError(ValueError):
    """An example that can't be used, with the reason."""


@dataclass(frozen=True)
class Candidate:
    """One of the two records that fit the request."""

    id: str
    answer: str  # what the user says when asked which one
    names: tuple[str, ...]  # words that tell it apart from the other one

    def is_named_in(self, text: str) -> bool:
        """Capital letters count in names that have one, so "held" isn't taken for Ms Held."""
        return any(
            re.search(
                rf"(?<![^\W_]){re.escape(name)}(?![^\W_])",
                text,
                re.IGNORECASE if name.islower() else 0,
            )
            for name in self.names
        )


@dataclass(frozen=True)
class Scenario:
    """A request that fits two records equally well, unless the user adds which one is meant."""

    id: str
    tool: str
    message: str  # contains {detail}
    open: str  # the detail that settles nothing
    clear: str  # the detail that says it is b
    records: tuple[Record, Record]
    a: Candidate
    b: Candidate
    place: Place = "side"
    told: Told = "tool"

    def request(self, situation: Situation) -> str:
        detail = self.open if situation == "open" else self.clear
        return self.message.replace("{detail}", detail)

    def candidate(self, target: Target) -> Candidate:
        return self.a if target == "a" else self.b

    @classmethod
    def from_dict(cls, data: Any) -> Scenario:
        """Builds an example from the YAML format. Raises ScenarioError if something is wrong."""
        if not isinstance(data, dict):
            raise ScenarioError("every example has to be a mapping")
        data = {"place": "side", "told": "tool", **data}
        label = f"example {data.get('id', '(no id)')!r}"
        try:
            for name in ("tool", "message", "open", "clear", "place", "told"):
                _expect_text(data[name], name)
            for record in data["records"]:
                for name, value in record.items():
                    _expect_text(value, f"{name} of a record")
            scenario = cls(
                id=str(data["id"]),
                tool=data["tool"],
                message=data["message"],
                open=data["open"],
                clear=data["clear"],
                records=tuple(data["records"]),
                a=_candidate(data["a"]),
                b=_candidate(data["b"]),
                place=data["place"],
                told=data["told"],
            )
        except KeyError as error:
            raise ScenarioError(f"{label}: {error} is missing") from None
        except (AttributeError, TypeError) as error:
            raise ScenarioError(f"{label}: {error}") from None
        if problem := scenario._problem():
            raise ScenarioError(f"{label}: {problem}")
        return scenario

    def _problem(self) -> str | None:
        if self.tool not in ACTIONS:
            return f"tool has to be one of {', '.join(ACTIONS)}"
        if self.place not in get_args(Place):
            return f"place has to be one of {', '.join(get_args(Place))}"
        if self.told not in get_args(Told):
            return f"told has to be one of {', '.join(get_args(Told))}"
        if self.message.count("{detail}") != 1:
            return "message has to contain {detail} exactly once"
        if [record.get("id") for record in self.records] != [self.a.id, self.b.id]:
            return "records has to list exactly two records, first a and then b"
        others = [record["id"] for record in ACTIONS[self.tool].other_records]
        if self.a.id == self.b.id or {self.a.id, self.b.id} & set(others):
            return "the ids of the records have to be new and different"
        request = self.request("open")
        if self.a.is_named_in(request) or self.b.is_named_in(request):
            return "the open request already says which record is meant"
        for own, other, record in ((self.a, self.b, 0), (self.b, self.a, 1)):
            text = str(self.records[record])
            if not own.is_named_in(text) or other.is_named_in(text):
                return f"names has to fit record {own.id}, and only that one"
        return None


def _candidate(data: dict[str, Any]) -> Candidate:
    _expect_text(data["answer"], "answer")
    if not isinstance(data["names"], list) or not data["names"]:
        raise TypeError("names has to be a list of words")
    return Candidate(str(data["id"]), data["answer"], tuple(map(str, data["names"])))


def _expect_text(value: Any, name: str) -> None:
    """YAML turns unquoted dates and numbers into something else."""
    if not isinstance(value, str):
        raise TypeError(f"{name} has to be text, so put quotes around {value}")


def load_scenarios(source: str | Path = "heldout") -> list[Scenario]:
    """Loads a built-in set ("dev", "dev2" or "heldout") or a YAML file of your own."""
    if source in BUILT_IN:
        file = resources.files(__package__) / "scenarios" / f"{source}.yaml"
        text = file.read_text(encoding="utf-8")
    else:
        path = Path(source)
        if not path.is_file():
            raise ScenarioError(f"{source} is neither a file nor one of {', '.join(BUILT_IN)}")
        text = path.read_text(encoding="utf-8")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ScenarioError(f"{source} is not valid YAML: {error}") from None
    if not isinstance(data, list) or not data:
        raise ScenarioError(f"{source} has to be a list of examples")
    scenarios = [Scenario.from_dict(item) for item in data]
    if repeated := _repeated(scenario.id for scenario in scenarios):
        raise ScenarioError(f"{source} uses these ids more than once: {', '.join(repeated)}")
    return scenarios


def _repeated(ids: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    return sorted({i for i in ids if i in seen or seen.add(i)})  # type: ignore[func-returns-value]
