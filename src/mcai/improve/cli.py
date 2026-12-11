"""CLI commands for bounded autonomous improvement."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mcai.config import Settings
from mcai.errors import ImprovementError
from mcai.project.detection import inspect_project

from .loop import ImprovementService


def _add_project_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--project",
        type=Path,
        required=True,
        help="explicit trusted project directory; all edits stay inside it",
    )


def register_improve_subparser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "improve",
        help="plan, review, apply, and run bounded mod improvements",
    )
    sub = parser.add_subparsers(dest="improve_command", required=True)

    plan = sub.add_parser("plan", help="inspect a project and write an improvement plan")
    _add_project_argument(plan)
    plan.add_argument("--goal", required=True, help="natural-language improvement goal")
    plan.add_argument("--no-research", action="store_true", help="skip knowledge lookup")
    plan.add_argument("--json", action="store_true")

    review = sub.add_parser("review", help="review a proposal diff without writing")
    _add_project_argument(review)
    review.add_argument("--plan", required=True, help="plan id under .mcai/improve/plans")
    source = review.add_mutually_exclusive_group()
    source.add_argument("--proposal", default=None, help="proposal id or JSON file")
    source.add_argument(
        "--generate",
        action="store_true",
        help="generate a proposal with the configured LLM",
    )
    review.add_argument("--json", action="store_true")

    apply = sub.add_parser("apply", help="apply a reviewed proposal after explicit approval")
    _add_project_argument(apply)
    apply.add_argument("--proposal", required=True, help="proposal id or JSON file")
    apply.add_argument(
        "--approve",
        action="store_true",
        help="required to write source; without it the diff is shown and the write is refused",
    )
    apply.add_argument("--json", action="store_true")

    run = sub.add_parser("run", help="run the bounded improve loop")
    _add_project_argument(run)
    run.add_argument("--goal", required=True, help="natural-language improvement goal")
    run.add_argument(
        "--approve",
        action="store_true",
        help="required to apply edits and run the build; without it the loop stops for approval",
    )
    run.add_argument("--max-iterations", type=int, default=None)
    run.add_argument("--timeout", type=float, default=None)
    run.add_argument(
        "--runtime-run",
        default=None,
        help="existing Phase 6 runtime run id to evaluate; no runtime is launched",
    )
    run.add_argument(
        "--reference",
        action="append",
        default=[],
        help="reference screenshot for visual comparison (repeatable)",
    )
    run.add_argument("--no-research", action="store_true", help="skip knowledge lookup")
    run.add_argument("--json", action="store_true")

    status = sub.add_parser("status", help="show the latest or selected improvement run")
    _add_project_argument(status)
    status.add_argument("--run", default=None, help="run id under .mcai/improve/runs")
    status.add_argument("--json", action="store_true")

    history = sub.add_parser("history", help="list persistent experiment records")
    _add_project_argument(history)
    history.add_argument("--limit", type=int, default=None)
    history.add_argument("--json", action="store_true")

    rollback = sub.add_parser("rollback", help="restore all backups from an experiment")
    _add_project_argument(rollback)
    rollback.add_argument("--run", required=True, dest="experiment_id", help="experiment id")
    rollback.add_argument(
        "--approve",
        action="store_true",
        help="required to restore source",
    )
    rollback.add_argument("--json", action="store_true")


def _print_proposal(proposal, *, json_output: bool) -> None:
    if json_output:
        print(json.dumps(proposal.to_dict(), indent=2, sort_keys=True))
        return
    print(f"Proposal: {proposal.proposal_id}")
    print(f"Plan: {proposal.plan_id}")
    print(f"Reviewed: {proposal.reviewed}")
    if proposal.review_warnings:
        for warning in proposal.review_warnings:
            print(f"warning: {warning}", file=sys.stderr)
    diff = proposal.to_diff()
    if diff:
        sys.stdout.write(diff)
        if not diff.endswith("\n"):
            sys.stdout.write("\n")


def _print_run(run, *, json_output: bool) -> None:
    if json_output:
        print(json.dumps(run.to_dict(), indent=2, sort_keys=True))
    else:
        sys.stdout.write(run.to_markdown())


def _print_history(records, *, json_output: bool) -> None:
    if json_output:
        print(json.dumps([item.to_dict() for item in records], indent=2, sort_keys=True))
        return
    if not records:
        print("No experiments recorded.")
        return
    for record in records:
        print(
            f"{record.experiment_id}  {record.status:18} {record.outcome:20} "
            f"{record.goal}"
        )


def handle_improve(args: argparse.Namespace, settings: Settings) -> int:
    project = inspect_project(args.project)
    service = ImprovementService(project, settings)

    if args.improve_command == "plan":
        plan = service.plan(args.goal, research=not args.no_research)
        if args.json:
            data = plan.to_dict()
            for excerpt in data["understanding"]["code_excerpts"]:
                excerpt["content"] = ""
                excerpt["truncated"] = True
            print(json.dumps(data, indent=2, sort_keys=True))
        else:
            sys.stdout.write(plan.to_markdown())
        return 0

    if args.improve_command == "review":
        proposal = service.review(
            args.plan,
            proposal_path=args.proposal,
            generate=args.generate,
        )
        _print_proposal(proposal, json_output=args.json)
        return 0

    if args.improve_command == "apply":
        proposal = service.load_proposal(args.proposal)
        if not proposal.reviewed:
            if not proposal.plan_id:
                raise ImprovementError("proposal has no plan id; run `mcai improve review` first")
            proposal = service.review(proposal.plan_id, proposal=proposal)
        if not args.approve:
            _print_proposal(proposal, json_output=args.json)
            print(
                "refusing to write source without --approve; no files were changed",
                file=sys.stderr,
            )
            return 2
        proposal, edits, experiment = service.apply(proposal, approve=True)
        if args.json:
            print(
                json.dumps(
                    {
                        "proposal": proposal.to_dict(),
                        "edits": [item.to_dict() for item in edits],
                        "experiment": experiment.to_dict(),
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            for edit in edits:
                print(f"Applied {edit.path}")
                if edit.backup:
                    print(f"Backup: {edit.backup}")
            print(f"Experiment: {experiment.experiment_id}")
        return 0

    if args.improve_command == "run":
        run = service.run(
            args.goal,
            approve=args.approve,
            max_iterations=args.max_iterations,
            timeout=args.timeout,
            runtime_run_id=args.runtime_run,
            references=tuple(args.reference),
            research=not args.no_research,
        )
        _print_run(run, json_output=args.json)
        if run.status == "approval_required":
            print(
                "approval required; review the saved proposal and re-run with --approve",
                file=sys.stderr,
            )
            return 2
        return 0 if run.status in {"completed", "applied"} else 1

    if args.improve_command == "status":
        run = service.status(args.run)
        _print_run(run, json_output=args.json)
        return 0

    if args.improve_command == "history":
        records = service.history(args.limit)
        _print_history(records, json_output=args.json)
        return 0

    if args.improve_command == "rollback":
        if not args.approve:
            record = service.repository.load_experiment(args.experiment_id)
            if args.json:
                print(json.dumps(record.to_dict(), indent=2, sort_keys=True))
            else:
                print(f"Experiment: {record.experiment_id}")
                for backup in record.backups:
                    print(f"Backup: {backup}")
            print(
                "refusing to restore source without --approve; no files were changed",
                file=sys.stderr,
            )
            return 2
        record = service.rollback(args.experiment_id, approve=True)
        if args.json:
            print(json.dumps(record.to_dict(), indent=2, sort_keys=True))
        else:
            print(f"Restored backups for experiment {record.experiment_id}")
        return 0

    raise ImprovementError(f"unknown improve command: {args.improve_command}")
