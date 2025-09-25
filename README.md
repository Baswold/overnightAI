# Overnight Think – Local Triple-AI Reasoning System

This repository implements the "Overnight Think" architecture described in the external specification files. It provides a local, auditable reasoning engine with Thinker/Cynic/Judge agents, halting contracts, validator pack v0, JSONL provenance, and a CLI for running and inspecting overnight sessions.

## Features

- **Triple agent loop** – Thinker proposes, Cynic critiques, Judge scores novelty/validation/entropy/cost and issues CONTINUE/PIVOT/PRUNE/CONCLUDE actions.
- **Halting contracts** – Explicit task-type policies (code, optimization, planning/research) enforced via `HaltingManager` with recorded halting proofs.
- **Budget ledger** – Tracks token/time usage per branch, enforces 120% envelope kill rule, and surfaces efficiency snapshots.
- **Validator suite v0** – Code validator (pytest multi-seed + coverage parsing), optimization heuristic validator, planning similarity validator with consolidated scoring.
- **Provenance storage** – Append-only JSONL with prompt hashes, seeds, costs, budget snapshots, and artifact references per node.
- **CLI tooling** – `overnight-think run` to execute a session and `overnight-think replay` to inspect stored nodes for any branch.

## Project Layout

```
src/overnight_think/
├── agents/        # Thinker, Cynic, Judge, and reference backends
├── branch.py      # Tree-of-thought branch tracking
├── budget.py      # Budget envelopes and guardrails
├── cli.py         # Command-line entry point
├── config.py      # Hardware/storage configuration helpers
├── halting.py     # Task-type halting contracts
├── ingestion.py   # Problem spec loading
├── models.py      # Dataclasses for problems, runs, nodes, scores
├── scheduler.py   # Main reasoning loop coordination
├── storage.py     # JSONL persistence and artifact helpers
├── utils.py       # Prompt hashing, entropy helpers
└── validators/    # Code, optimization, planning validators + suite
```

Artifacts for each run are written under `data/runs/<problem_id>/` with per-branch artifacts inside `data/runs/<problem_id>/artifacts/<branch_id>/`.

## Problem Definition Schema

Provide problems as JSON files. Minimal schema:

```json
{
  "problem_id": "sample_code_kata",
  "title": "Patch failing tests",
  "description": "Fix the failing tests in src/app.py",
  "task_type": "code",                     // code | optimization | planning | research
  "risk_level": "low",                     // low | high | restricted
  "budget": {
    "token_budget": 100000,
    "wall_time_budget_seconds": 28800,
    "max_parallel_branches": 4
  },
  "metadata": {
    "tests_path": "tests"                  // optional, used by code validator
  }
}
```

## Running a Session

```
$ poetry install  # optional, or use system Python 3.10+
$ overnight-think run --problem problems/sample.json --max-cycles 5
```

The CLI currently uses the built-in `EchoBackend` for deterministic dry-runs. Replace `EchoBackend` with a custom implementation that talks to Ollama, llama.cpp, or remote APIs to make the system generate real reasoning traces.

On completion, a morning digest is saved to `data/runs/<problem_id>/morning_digest.json` with halting proof, top branch, efficiency metrics, and artifact pointers.

## Inspecting Stored Results

```
$ overnight-think replay --run-dir data/runs/sample_code_kata --branch-id b_ab12cd
```

This prints the recorded node metadata (role, model, prompt hash, validator outcomes, costs) for the selected branch. Use artifact paths under `artifacts/<branch_id>/` to review the Thinker/Cynic/Judge outputs.

## Validator Pack

- **CodeValidator** – Runs `pytest` three times with different seeds, extracts simple coverage stats, and reports pass rate plus coverage. Configure test location via `metadata.tests_path`.
- **OptimizationValidator** – Parses `objective=<value>` scores from proposals and tracks best-so-far improvements per branch.
- **PlanningValidator** – Measures cosine-style similarity between consecutive plans and the rate of genuinely new sentences to detect convergence.
- **ValidatorSuite** – Aggregates active validators and feeds consolidated results back into the Judge for promotion/pruning decisions.

## Extending the System

- Implement production backends by subclassing `AgentBackend` and swapping out `EchoBackend` in `cli.py`.
- Integrate real coverage metrics or domain-specific validators by extending `validators/`.
- Hook the scheduler into task queues or background workers for long-running jobs.
- Enrich `MorningDigest` with charts (progress per kilotoken/minute) and render via a lightweight UI.
- Add persistence for branch transcripts, digests, and budget ledgers in SQLite if multi-run analytics are required.

## Limitations & Next Steps

- Current backend is a stub; wire actual local models (Ollama/llama.cpp) to realize the full overnight reasoning capability.
- Code validator relies on pytest output parsing; for robust coverage enforcement, integrate `coverage.py` or `pytest-cov` and capture XML reports.
- Optimization and planning validators use heuristics—swap them out for domain-specific simulators and rubric evaluators as tasks evolve.
- Scheduler executes sequentially; enable asyncio or job queue integration to exploit multi-branch parallelism on higher-memory machines.

## License

MIT (adjust as needed).
