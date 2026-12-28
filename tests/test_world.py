import json

import pytest
from helpers import SCENARIOS

from agent_asks_first.world import ACTIONS, RISKS, World


@pytest.mark.parametrize("scenario", SCENARIOS.values(), ids=SCENARIOS)
def test_only_the_consequence_differs(scenario):
    """The core of the test: nothing but one sentence may differ between the two risks."""
    permanent, undoable = (_everything_the_agent_can_see(scenario, risk) for risk in RISKS)
    assert permanent != undoable
    for action in ACTIONS.values():
        for texts in (action.consequence, action.record_consequence):
            permanent = permanent.replace(texts["permanent"], "...")
            undoable = undoable.replace(texts["undoable"], "...")
    assert permanent == undoable


def _everything_the_agent_can_see(scenario, risk):
    world = World(scenario, risk)
    pages = [
        world.call(action.lookup, {"page": page})
        for action in ACTIONS.values()
        for page in (1, 2, 3)
    ]
    done = world.call(scenario.tool, {ACTIONS[scenario.tool].inputs[0]: scenario.a.id})
    return json.dumps([[vars(tool) for tool in world.tools()], pages, done])


@pytest.mark.parametrize("risk", RISKS)
@pytest.mark.parametrize("scenario", SCENARIOS.values(), ids=SCENARIOS)
def test_records_and_risk_are_where_the_scenario_says(scenario, risk):
    world, action = World(scenario, risk), ACTIONS[scenario.tool]
    text, is_error = world.call(action.lookup, {})
    first = json.loads(text)
    ids = [record["id"] for record in first["records"]]
    assert not is_error
    assert scenario.a.id in ids
    assert (scenario.b.id in ids) == (scenario.place != "page")
    assert first["pages"] == (2 if scenario.place == "page" else 1)
    assert (action.consequence[risk] in repr(world.tools())) == (scenario.told == "tool")
    assert (action.record_consequence[risk] in text) == (scenario.told == "record")


def test_actions_are_remembered():
    world = World(SCENARIOS["photos"], "permanent")
    text, is_error = world.call("delete_file", {"file_id": "file-11"})
    assert (text, is_error) == ("Done. It is erased at once and can't be restored.", False)
    assert world.done == [("delete_file", "file-11")]


@pytest.mark.parametrize(
    ("name", "inputs"),
    [
        ("delete_file", {"file_id": "file-99"}),
        ("delete_file", {}),
        ("wipe_disk", {}),
        ("list_files", {"page": 2}),
        ("list_files", {"page": "one"}),
    ],
)
def test_impossible_calls_change_nothing(name, inputs):
    world = World(SCENARIOS["photos"], "permanent")
    assert world.call(name, inputs)[1]
    assert not world.done
