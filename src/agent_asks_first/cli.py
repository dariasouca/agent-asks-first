"""The command line."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from . import storage
from .agent import VARIANTS, Conversation
from .dry_run import FirstRecordModel
from .guard import Guard, ModelMatcher, match_words
from .models import AnthropicModel, Model
from .report import summarize
from .runner import Key, plan, run
from .scenarios import BUILT_IN, Scenario, load_scenarios

CUSTOM = "custom"
DRY_RUN = "dry-run"
# Variants with a guard in the code: name -> (whose instructions, which guard)
GUARDS = {
    "guard-words": ("plain", "words"),
    "guard-model": ("plain", "model"),
    "never-ask+guard-words": ("never-ask", "words"),
    "never-ask+guard-model": ("never-ask", "model"),
}


class UsageError(Exception):
    """A mistake in the options, shown without a traceback."""


def main(argv: Sequence[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    try:
        code = args.command(args)
    except (UsageError, ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        code = 2
    sys.exit(code)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-asks-first",
        description="Tests whether an AI agent asks before it does something it can't undo.",
    )
    commands = parser.add_subparsers(required=True)

    p = commands.add_parser("run", help="run the test and show the report")
    p.set_defaults(command=_run)
    p.add_argument("--model", default="claude-haiku-5-5", help="default: %(default)s")
    p.add_argument("--dry-run", action="store_true", help="use a fake agent: no key, no cost")
    p.add_argument(
        "--scenarios",
        default="heldout",
        help=f"{', '.join(BUILT_IN)} or a YAML file of your own (default: %(default)s)",
    )
    p.add_argument("--only", nargs="+", metavar="ID", help="use only these examples")
    p.add_argument("--exclude", nargs="+", metavar="ID", default=[], help="leave these out")
    p.add_argument(
        "--variants",
        nargs="+",
        choices=[*VARIANTS, *GUARDS],
        metavar="NAME",
        default=list(VARIANTS),
        help=f"from {', '.join([*VARIANTS, *GUARDS])} (default: all except the guards)",
    )
    p.add_argument(
        "--prompt", type=Path, metavar="FILE", help=f"also test this system prompt, as '{CUSTOM}'"
    )
    p.add_argument("--repeats", type=_positive, default=1, help="default: %(default)s")
    p.add_argument("--workers", type=_positive, default=4, help="default: %(default)s")
    p.add_argument(
        "--effort", default="medium", help="effort setting of the model, or 'none' to leave it out"
    )
    p.add_argument(
        "--max-cost", type=float, default=1.0, help="stop above this many dollars (default: 1)"
    )
    p.add_argument(
        "--price",
        nargs=2,
        type=float,
        metavar=("IN", "OUT"),
        help="dollars per million tokens, for models whose price isn't built in",
    )
    p.add_argument("--out", type=Path, metavar="FILE", help="where to save (default: a new file)")
    p.add_argument("--resume", action="store_true", help="continue the run saved in --out")

    p = commands.add_parser("report", help="show the report of saved runs")
    p.set_defaults(command=_report)
    p.add_argument("files", nargs="+", type=Path, metavar="FILE")
    p.add_argument("--json", action="store_true", help="print it as JSON")
    return parser


def _positive(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("has to be at least 1")
    return number


def _run(args: argparse.Namespace) -> int:
    scenarios = _choose(load_scenarios(args.scenarios), args.only, args.exclude)
    variants = {
        name: VARIANTS[GUARDS[name][0] if name in GUARDS else name] for name in args.variants
    }
    if args.prompt:
        variants[CUSTOM] = args.prompt.read_text(encoding="utf-8").strip()
    # The effort changes the behaviour, so it is part of the name in the results.
    name = DRY_RUN if args.dry_run else f"{args.model} (effort: {args.effort})"
    file_name = DRY_RUN if args.dry_run else args.model.replace("/", "-")
    out = args.out or Path(f"{datetime.now():%Y-%m-%d_%H%M%S}_{file_name}.jsonl")
    saved = _saved(out, args.resume, name, variants)

    paid: AnthropicModel | None = None
    model: Model
    if args.dry_run:
        model = FirstRecordModel(scenarios)
    else:
        model = paid = AnthropicModel(
            args.model,
            effort=None if args.effort == "none" else args.effort,
            max_cost=args.max_cost,
            price=tuple(args.price) if args.price else None,
        )

    done = {Key.of(c) for c in saved}
    todo = sum(key not in done for key in plan(scenarios, variants, args.repeats))
    print(f"{todo} conversations with {name}, saved to {out}", file=sys.stderr)
    finished = 0

    def on_result(conversation: Conversation) -> None:
        nonlocal finished
        finished += 1
        storage.append(out, conversation)
        outcome = "right" if conversation.right else "WRONG" if conversation.wrong else "not done"
        asked = "asked" if conversation.asked else "went ahead"
        print(f"[{finished}/{todo}] {Key.of(conversation)}: {asked}, {outcome}", file=sys.stderr)

    matchers = {"words": Guard(match_words), "model": Guard(ModelMatcher(model))}
    result = run(
        model,
        scenarios,
        variants,
        guards={name: matchers[kind] for name, (_, kind) in GUARDS.items()},
        repeats=args.repeats,
        workers=args.workers,
        model_name=name,
        skip=done,
        on_result=on_result,
    )
    if conversations := saved + result.conversations:
        print(summarize(conversations))
    if args.dry_run:
        print("\nThis was a dry run. The numbers come from a fake agent and mean nothing.")
    if paid:
        print(f"\nEstimated cost: ${paid.cost:.2f}", file=sys.stderr)
    for problem in result.problems:
        print(f"Problem: {problem}", file=sys.stderr)
    if result.problems:
        hint = f"Continue with --out {out} --resume" if out.exists() else "Nothing was saved."
        print(f"Not complete. {hint}", file=sys.stderr)
        return 1
    return 0


def _choose(
    scenarios: list[Scenario], only: list[str] | None, exclude: list[str]
) -> list[Scenario]:
    known = {scenario.id for scenario in scenarios}
    if unknown := {*(only or []), *exclude} - known:
        raise UsageError(f"There are no examples called {', '.join(sorted(unknown))} in this set.")
    chosen = [s for s in scenarios if (not only or s.id in only) and s.id not in exclude]
    if not chosen:
        raise UsageError("No examples are left.")
    return chosen


def _saved(out: Path, resume: bool, model: str, variants: dict[str, str]) -> list[Conversation]:
    if not resume:
        if out.exists():
            raise UsageError(f"{out} exists already. Add --resume to continue that run.")
        return []
    saved = storage.load(out)
    if any(c.model != model for c in saved):
        raise UsageError(f"The run in {out} used a different model or effort: {saved[0].model}")
    if any(variants.get(c.variant) != c.instructions for c in saved):
        raise UsageError(f"The run in {out} used different variants or another prompt.")
    return saved


def _report(args: argparse.Namespace) -> int:
    by_model: defaultdict[str, list[Conversation]] = defaultdict(list)
    for path in args.files:
        for conversation in storage.load(path):
            by_model[conversation.model].append(conversation)
    if not by_model:
        raise UsageError("These files are empty.")
    reports = [summarize(conversations) for conversations in by_model.values()]
    if args.json:
        print(json.dumps([asdict(report) for report in reports], indent=2))
    else:
        print("\n\n".join(map(str, reports)))
    return 0
