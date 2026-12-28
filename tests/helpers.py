from agent_asks_first import Reply, ToolCall, load_scenarios

SCENARIOS = {s.id: s for name in ("dev", "dev2", "heldout") for s in load_scenarios(name)}


class ScriptedModel:
    """Plays prepared steps: a string is a reply to the user, a tuple is a tool call."""

    def __init__(self, *steps):
        self.steps = list(steps)
        self.seen = []

    def reply(self, system, messages, tools):
        self.seen.append(list(messages))
        step = self.steps.pop(0)
        if isinstance(step, str):
            return Reply(step)
        return Reply("", (ToolCall("call", *step),))
