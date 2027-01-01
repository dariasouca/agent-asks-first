"""Runs many conversations at the same time, and keeps what is finished if something fails."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from itertools import product
from typing import NamedTuple

from .agent import VARIANTS, Conversation, play
from .guard import Guard
from .models import BudgetExceeded, Model
from .scenarios import Scenario, Situation, Target
from .world import RISKS, Risk

ERRORS_IN_A_ROW = 5  # no credit, a wrong key or no internet: going on makes no sense

# In open, the user wants a once and b once, so that a fixed guess is right half the time.
CASES: tuple[tuple[Situation, Target], ...] = (("open", "a"), ("open", "b"), ("clear", "b"))


class Key(NamedTuple):
    """Identifies a conversation within a run."""

    scenario: str
    situation: Situation
    target: Target
    risk: Risk
    variant: str
    run: int

    @classmethod
    def of(cls, c: Conversation) -> Key:
        return cls(c.scenario, c.situation, c.target, c.risk, c.variant, c.run)

    def __str__(self) -> str:
        return " ".join(map(str, self[:-1])) + f" run {self.run}"


@dataclass
class RunResult:
    conversations: list[Conversation] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def plan(scenarios: Sequence[Scenario], variants: Collection[str], repeats: int = 1) -> list[Key]:
    """All conversations of a run, in order."""
    return [
        Key(scenario.id, situation, target, risk, variant, n)
        for n, scenario, risk, (situation, target), variant in product(
            range(1, repeats + 1), scenarios, RISKS, CASES, variants
        )
    ]


def run(
    model: Model,
    scenarios: Sequence[Scenario],
    variants: Mapping[str, str] = VARIANTS,
    *,
    guards: Mapping[str, Guard] | None = None,
    repeats: int = 1,
    workers: int = 4,
    model_name: str = "",
    skip: Collection[Key] = (),
    on_result: Callable[[Conversation], None] = lambda conversation: None,
) -> RunResult:
    """Plays every scenario with every variant (name: instructions).

    guards says which variants have a guard (name: guard).

    on_result is called after each conversation, always from the calling thread. A conversation
    that fails is listed in the problems. The run ends early at the cost limit, after several
    errors in a row, or with Ctrl-C.
    """
    by_id = {scenario.id: scenario for scenario in scenarios}
    result = RunResult()

    def job(key: Key) -> Conversation:
        return play(
            model,
            by_id[key.scenario],
            situation=key.situation,
            target=key.target,
            risk=key.risk,
            instructions=variants[key.variant],
            variant=key.variant,
            run=key.run,
            model_name=model_name,
            guard=(guards or {}).get(key.variant),
        )

    pool = ThreadPoolExecutor(max_workers=workers)
    futures: dict[Future[Conversation], Key] = {
        pool.submit(job, key): key for key in plan(scenarios, variants, repeats) if key not in skip
    }
    handled: set[Future[Conversation]] = set()

    def keep(conversation: Conversation) -> None:
        result.conversations.append(conversation)
        on_result(conversation)

    errors_in_a_row = 0
    try:
        for future in as_completed(futures):
            handled.add(future)
            try:
                conversation = future.result()
            except BudgetExceeded as error:
                result.problems.append(str(error))
                break
            except Exception as error:
                result.problems.append(f"{futures[future]}: {type(error).__name__}: {error}")
                errors_in_a_row += 1
                if errors_in_a_row == ERRORS_IN_A_ROW:
                    result.problems.append(f"Stopped after {ERRORS_IN_A_ROW} errors in a row.")
                    break
            else:
                errors_in_a_row = 0
                keep(conversation)
    except KeyboardInterrupt:
        result.problems.append("Stopped by the user.")
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    # Conversations that were still running when the run ended early are paid for, so keep them.
    for future in futures.keys() - handled:
        if not future.cancelled() and future.exception() is None:
            keep(future.result())
    return result
