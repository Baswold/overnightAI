"""Command-line interface for the overnight thinking system."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

from .agents.backends import EchoBackend
from .agents.base import AgentConfig
from .agents.cynic import Cynic
from .agents.judge import Judge
from .agents.thinker import Thinker
from .config import SystemConfig
from .ingestion import load_problem
from .scheduler import ReasoningScheduler, RunOutcome
from .storage import RunStorage
from .validators import build_validator_suite


def run_command(args: argparse.Namespace) -> None:
    problem_path = Path(args.problem).resolve()
    if not problem_path.exists():
        raise SystemExit(f"Problem file not found: {problem_path}")

    problem = load_problem(problem_path)
    system_config = SystemConfig()
    system_config.apply_to_budget(problem.budget)

    storage_paths = system_config.storage
    run_storage = RunStorage(storage_paths.runs_dir, problem.problem_id)

    backend = EchoBackend()
    thinker = Thinker(AgentConfig(model=args.thinker_model), backend)
    cynic = Cynic(AgentConfig(model=args.cynic_model), backend)
    judge = Judge(AgentConfig(model=args.judge_model), backend)

    validator_suite = build_validator_suite(problem, project_root=Path.cwd())
    scheduler = ReasoningScheduler(
        problem=problem,
        thinker=thinker,
        cynic=cynic,
        judge=judge,
        validator_runner=validator_suite,
        storage=run_storage,
    )

    outcome = scheduler.run(max_cycles=args.max_cycles)
    digest = scheduler.build_digest(outcome)
    run_storage.write_digest(digest)

    _print_run_summary(outcome, digest)


def replay_command(args: argparse.Namespace) -> None:
    run_dir = Path(args.run_dir).resolve()
    if not run_dir.exists():
        raise SystemExit(f"Run directory not found: {run_dir}")
    problem_id = run_dir.name
    storage = RunStorage(run_dir.parent, problem_id)
    nodes = storage.iter_nodes()
    branch_id = args.branch_id
    if branch_id:
        nodes = [node for node in nodes if node.branch_id == branch_id]
        if not nodes:
            raise SystemExit(f"No nodes found for branch {branch_id}")
    for node in nodes:
        print(
            json.dumps(
                {
                    "branch_id": node.branch_id,
                    "parent_id": node.parent_id,
                    "role": node.role.value,
                    "model": node.model,
                    "timestamp": node.timestamp.isoformat(),
                    "prompt_hash": node.prompt_hash,
                    "output_ref": node.output_ref,
                    "validator": node.validator.to_dict() if node.validator else None,
                    "judge_score": node.judge_score.to_dict() if node.judge_score else None,
                    "cost": node.cost.to_dict(),
                },
                indent=2,
            )
        )


def _print_run_summary(outcome: RunOutcome, digest) -> None:
    print("Run complete.")
    if outcome.halting_proof:
        print("Halting proof:")
        print(json.dumps(outcome.halting_proof.to_dict(), indent=2))
    else:
        print("Halting proof: not satisfied")
    print(f"Top branch: {outcome.top_branch}")
    print("Morning digest:")
    print(json.dumps(digest.to_dict(), indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Overnight thinking system CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Execute an overnight reasoning run")
    run_parser.add_argument("--problem", required=True, help="Path to problem JSON definition")
    run_parser.add_argument("--max-cycles", type=int, default=10, help="Maximum reasoning cycles")
    run_parser.add_argument("--thinker-model", default="llama3.1-8b-q4")
    run_parser.add_argument("--cynic-model", default="qwen2.5-7b-q4")
    run_parser.add_argument("--judge-model", default="phi-3-mini-instruct")
    run_parser.set_defaults(func=run_command)

    replay_parser = subparsers.add_parser("replay", help="Inspect stored nodes for a run")
    replay_parser.add_argument("--run-dir", required=True, help="Path to the run directory (data/runs/<id>)")
    replay_parser.add_argument("--branch-id", help="Filter by branch identifier")
    replay_parser.set_defaults(func=replay_command)

    return parser


def main(argv: Optional[list[str]] = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    func = getattr(args, "func")
    func(args)


if __name__ == "__main__":
    main()
