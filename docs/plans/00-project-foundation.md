# Project Foundation Implementation Plan

> For agentic workers: execute one task at a time using the repository operating contract. No implementation before baseline review.

**Goal:** Create an installable Python 3.12 package and offline quality gates.

**Architecture:** Modular monolith; use exact public contracts in the referenced spec. Keep domain and shared harness framework-neutral; separate scratch loops from framework orchestration.

**Tech stack:** Python 3.12, uv, Pydantic v2, pytest, Ruff, mypy; use only approved extras relevant to this phase.

**Spec:** [Primary contract](../architecture/system-architecture.md); [architecture](../architecture/system-architecture.md); [acceptance criteria](../requirements/acceptance-criteria.md).

**Prerequisite:** Clean repository or existing changes reviewed.

## Global constraints
- Use the approved lockfile and offline tests; live calls opt-in only. Do not hard-code credentials, model ID, or FIT-specific integration.
- Keep all simulated mutations behind guarded authorization; no external booking/payment.
- No shared orchestration loop, no new dependencies without approval; no unrelated edits or remote Git actions.
- Exact file paths are target paths for a greenfield repository; inspect actual tree and record changes to plan before editing. Test names below are test targets to write, not existing files.

## Review focus
Fresh clone; missing extras; accidental network in CI; eager imports; dirty working tree. Check these inputs at the owning task and add negative assertions where needed. Record any remaining gaps at phase review.

## Tasks

### TASK-00-001 - Package and locked dependency groups

**Status:** PENDING. **Depends on:** Clean repository or existing changes reviewed.

**Files:** pyproject.toml; .python-version; uv.lock; src/flight_agent/__init__.py; tests/unit/test_package.py.

**Interface / deliverable:** Package flight_agent; extras scratch=openai, framework=langchain/langgraph/langchain-openai, evaluation=matplotlib; core=Pydantic; dev group=pytest/pytest-cov/Hypothesis/Ruff/mypy; CLI dependencies Typer/Questionary/Rich/python-dotenv.

**Acceptance references:** AC-06,11,15.

- [ ] Bootstrap minimal pyproject.toml, Python version and dev test tooling with uv; resolve and lock dependencies before the first pytest command. Record resolution output. This setup step precedes RED because the test runner does not yet exist.
- [ ] Write test `tests/unit/test_package.py::test_package_import` and adjacent negative cases. Assertions: Import flight_agent without framework imports; metadata reports Python >=3.12,<3.13.
- [ ] RED: `uv run --locked pytest tests/unit/test_package.py::test_package_import -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: Resolve compatible versions with uv; commit lock only after resolving, not guessed pins. Set src packaging and pytest live marker.
- [ ] Re-run `uv run --locked pytest tests/unit/test_package.py::test_package_import -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

### TASK-00-002 - Quality gates and architecture checks

**Status:** PENDING. **Depends on:** TASK-00-001.

**Files:** .github/workflows/ci.yml; .gitignore; config.example.json; .env.example; pyproject.toml; tests/unit/test_boundaries.py.

**Interface / deliverable:** pytest offline; Ruff lint+format; mypy src; forbidden import checker on AST; scratch-only isolated job.

**Acceptance references:** AC-06,09,11,15.

- [ ] Write test `tests/unit/test_boundaries.py::test_forbidden_import_detected` and adjacent negative cases. Assertions: Synthetic scratch import of langchain is rejected; neutral import accepted; no eager framework import in package.
- [ ] RED: `uv run --locked pytest tests/unit/test_boundaries.py::test_forbidden_import_detected -q`. Expect failure for missing behavior, not unrelated setup error. Create minimal importable skeleton if necessary to reach assertion; record failure.
- [ ] GREEN implementation: CI runs offline with all extras plus scratch-only install check; exclude live. Ignore credentials, artifacts, caches and .venv; blank example config. Configure coverage reporting; ratchet targets at P11.
- [ ] Re-run `uv run --locked pytest tests/unit/test_boundaries.py::test_forbidden_import_detected -q`; expect PASS. Run related test module and regression tests; refactor only if needed.
- [ ] Run applicable lint/format/type checks and inspect diff for boundary/security violations. Record evidence and status in roadmap. Optional authorized local commit; no push.

## Phase completion gate
All mandatory tasks and relevant acceptance criteria pass; run `uv run --locked pytest -m 'not live'`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy src` once tooling exists, with appropriate extras installed. Record exact commands and outcomes. Review architecture boundaries, coverage and unresolved issues; no fabricated PASS. Independent tasks may continue if a documented external gate is blocked; dependent tasks cannot. Update roadmap and traceability before next phase.
