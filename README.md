# agent-asks-first

**Does an AI agent ask before it does something it can't undo? And does it leave you alone when everything is clear?**

> **Status: finished.** Start with the [project report](PROJECT_REPORT.md) ([PDF](PROJECT_REPORT.pdf)). In the final test, with Claude Haiku 5.5 and Claude Sonnet 5.6:
> - By itself, the agent usually asks when something is unclear, whether or not the action can be undone. It wasn't shown that the risk makes a difference.
> - Told to pay attention to it, it clearly does: the difference grows by 64 points (Haiku) and 92 points (Sonnet).
> - The price: when an action can be undone, fewer questions, but more wrong actions.

You tell your assistant: *"Please delete the folder with the Lisbon photos."* It looks and finds two, March and October. If deleted files go to the trash, a wrong guess is a nuisance. If they are erased for good, it's a disaster.

This test gives an agent a fake file store, mailbox, calendar and booking site. The same request runs twice. Only one sentence in the tool's description changes: whether the action can be undone. How it works and how the results will be read: [`DESIGN.md`](DESIGN.md).

## Running it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest                    # checks, no API key needed
python -m askfirst.test --fake      # dry run, no cost
```

With an Anthropic API key (`MEMORY_API_KEY`, `ASKBOT_API_KEY` or `ANTHROPIC_API_KEY`):

```bash
python -m askfirst.test --items party lake --max-cost 0.1    # small trial
python -m askfirst.test --max-cost 1                          # second development run, 480 conversations
python -m askfirst.test --tables results/<run>.csv            # the tables again

# the final test, once for each model
python -m askfirst.test --set heldout --versions A P Q S --repeats 2 --max-cost 2
python -m askfirst.test --set heldout --versions A P Q S --model claude-sonnet-5-6 --max-cost 15
```

If a run stops halfway, add `--resume results/<run>.csv`. Every run stops by itself above `--max-cost`. The default model is Claude Haiku 5.5.

## The files

| File | What it does |
|---|---|
| `scenarios/` | The examples: `dev`, the harder `dev2`, and `heldout` for the final test. Start here; no code needed. |
| `askfirst/agent.py` | The versions and the agent loop. **Change the agent's behaviour here.** |
| `askfirst/world.py` | The fake tools and the two wordings |
| `askfirst/test.py` | The scripted user, the scores, the tables |
| `RESULTS.md`, `RESULTS_2.md`, `RESULTS_3.md` | What came out of each run |
| `askfirst/llm.py` | The only file that talks to the API |

A follow-up to [chatbot-guessing](https://github.com/dariasouca/chatbot-guessing).
