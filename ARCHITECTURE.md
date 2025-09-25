# Overnight Thinking System – Architecture Outline

This document captures the initial module layout and key responsibilities derived from the external specification bundle.

## High-Level Components

1. **Problem Ingestion & Configuration**
   - Parse problem description, type, and budget constraints.
   - Apply risk tags (low/high/restricted) to guard tool usage.

2. **Reasoning Tree & Storage**
   - Maintain a tree of `NodeRecord` entries persisted to JSONL for replay.
   - Each node stores provenance metadata (model version, seed, prompt hash, validator results, judge score, cost snapshot).

3. **Agent Layer**
   - **Thinker** – generates proposals.
   - **Cynic** – critiques proposals and surfaces risks.
   - **Judge** – scores progress (`novelty_delta`, `validator_delta`, `entropy_delta`, `token_cost_delta`) and emits actions: CONTINUE, PIVOT, PRUNE, CONCLUDE.
   - Agents expose a shared interface for pluggable backends (local LLM, API, or scripted stub for tests).

4. **Validator Pack v0**
   - Code validator (pytest + coverage runner with flaky-detection stubs).
   - Optimization validator (iterative tracker with stagnation detection).
   - Planning validator (rubric-based scoring using similarity metrics placeholder).

5. **Halting Contracts**
   - Concrete policies per problem type (code, optimization, planning/research) with thresholds pulled from the spec bundle.
   - Emit explicit halting proofs recorded in the run digest.

6. **Budget Ledger**
   - Track token usage, wall-clock time, and branch allocation envelopes.
   - Enforce termination when envelopes exceed 120% without validator gains.

7. **Scheduler / Loop**
   - Coordinate cycles: Thinker proposals → Cynic critiques → Validators → Judge decision → Tree updates.
   - Respect RAM-based branching limits defined in config (sequential/parallel).

8. **CLI / Tooling**
   - Entry point to launch overnight run, inspect status, and replay a branch (`replay <branch_id>`).
   - Produce morning digest summarizing top solution, halting proof, budget efficiency, and artifact references.

## Directory Layout (planned)

```
code_and_project/
├── ARCHITECTURE.md
├── pyproject.toml
├── src/overnight_think/
│   ├── __init__.py
│   ├── config.py
│   ├── ingestion.py
│   ├── models.py
│   ├── storage.py
│   ├── branch.py
│   ├── budget.py
│   ├── halting.py
│   ├── scheduler.py
│   ├── digest.py
│   ├── cli.py
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── thinker.py
│   │   ├── cynic.py
│   │   └── judge.py
│   └── validators/
│       ├── __init__.py
│       ├── base.py
│       ├── code.py
│       ├── optimization.py
│       └── planning.py
├── data/
│   └── runs/ (JSONL checkpoints + artifacts)
└── README.md
```

## Key Design Notes

- Storage uses append-only JSONL plus filesystem artifacts directories per branch.
- Scheduler designed for sequential execution by default; concurrency hooks left as extension points.
- CLI uses standard library `argparse` to avoid external deps.
- Budget ledger and judge thresholds match the numerical values supplied in the spec documents.
- Validators expose a uniform `ValidatorResult` object to simplify Judge scoring integration.

This outline is the reference for the implementation that follows.
