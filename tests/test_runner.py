import threading

from helpers import SCENARIOS

from agent_asks_first import Reply, run
from agent_asks_first.dry_run import FirstRecordModel
from agent_asks_first.models import BudgetExceeded
from agent_asks_first.runner import Key, plan

PHOTOS = [SCENARIOS["photos"]]


class FailingModel:
    """Fails for good after some calls."""

    def __init__(self, error, after=0):
        self.error, self.left, self.lock = error, after, threading.Lock()

    def reply(self, system, messages, tools):
        with self.lock:
            self.left -= 1
            if self.left < 0:
                raise self.error
        return Reply("Which one?")


def test_every_case_is_played_once():
    keys = plan(PHOTOS, ["plain", "advice"], repeats=2)
    assert len(keys) == len(set(keys)) == 1 * 2 * 3 * 2 * 2  # scenario, risk, case, variant, run
    seen = []
    result = run(FirstRecordModel(PHOTOS), PHOTOS, repeats=2, on_result=seen.append)
    assert not result.problems
    assert seen == result.conversations
    assert {Key.of(c) for c in seen} == set(
        plan(PHOTOS, ["plain", "advice", "always-ask", "never-ask"], repeats=2)
    )


def test_a_fixed_guess_is_right_half_the_time():
    result = run(FirstRecordModel(PHOTOS), PHOTOS, {"plain": ""})
    is_open = [c.right for c in result.conversations if c.situation == "open"]
    assert sorted(is_open) == [False, False, True, True]


def test_finished_conversations_are_skipped():
    done = plan(PHOTOS, ["plain"])[:4]
    result = run(FirstRecordModel(PHOTOS), PHOTOS, {"plain": ""}, skip=done)
    assert len(result.conversations) == 2


def test_stops_after_errors_in_a_row():
    result = run(FailingModel(ValueError("no key")), PHOTOS, repeats=20, workers=1)
    assert not result.conversations
    assert len(result.problems) == 6
    assert result.problems[0].endswith("ValueError: no key")
    assert result.problems[-1] == "Stopped after 5 errors in a row."


def test_keeps_what_is_finished_at_the_cost_limit():
    # Three replies per conversation: the first two finish, the third one is cut off.
    result = run(FailingModel(BudgetExceeded("too much"), after=7), PHOTOS, workers=1)
    assert len(result.conversations) == 2
    assert result.problems == ["too much"]
