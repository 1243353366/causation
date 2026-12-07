# Independent review — checking the checker

AI review reads code and tends to share the code's own assumptions.
`scripts/independent_check.py` is deliberately *not* another reviewer.
It is deterministic, stdlib-only, and built around one question:

> **What did we fail to test, and what did we assume without checking?**

## The layers (kept separate on purpose)

| Layer | Tool here | Answers |
|---|---|---|
| Hypothesis generation | AI review + this script's assumption scan | Does it *look* suspicious? |
| Behavioural verification | This script actually *executes* pytest | Does it behave under tested conditions? |
| Gap detection | Untested-symbol, negative-test & integration audits | What was never tested at all? |
| Human judgment | You | Requirements, assumptions, design — not automatable |

Four AI approvals that share one assumption are not four validations.
This script shares no assumptions with the code it checks: expectations
come from names, structure, and executed behaviour.

## What it checks

1. **Execution** — runs the suite itself; never trusts a "tests pass" claim.
2. **Untested code** — every public function/class must be named by a test.
3. **Untested assumptions** — bare `except`, `except: pass`, `eval/exec`,
   `shell=True`, `verify=False`, `pickle.loads`, HTTP without timeout,
   `TODO/FIXME`, `assert` as runtime validation.
4. **Negative tests** — malformed, empty, duplicate/repeat, tamper,
   unauthorised, unavailable/timeout, concurrent/conflict.
   A suite that only checks things *work* is incomplete.
5. **Integration** — at least one test exercising ≥2 modules together.
6. **Circular imports** between source modules.
7. **Coverage honesty** — reports UNKNOWN if coverage.py is absent.
   It will never invent a percentage.
8. **Supply-chain audit** — calls `causation.supply.audit_repo` on
   the repo: forbidden patterns (network / process / dynamic code /
   secrets / unsafe deserialization / native code) in the shipped
   runtime, runtime dependencies, binary files. A finding is
   critical; the audit failing fails the check. On a repo without
   `causation.supply` it says so as a warning instead of silently
   passing.

## First run on Causation (the humbling part)

```
Tests executed: passed (4 passed)          <- looked green
Public symbols: 21, untested: 12           <- half the code, no test
Negative categories present: 1 of 7        <- only "tamper"
```

100%-passing tests, materially incomplete verification — exactly the
failure mode this script exists to catch. Those gaps were then closed
with tests written from expected behaviour (`tests/test_independent_gaps.py`):
12 tests, 0 untested symbols, 5 of 7 negative categories.

## Still honestly open

- **pytest missing on a fresh machine** — the checker *executes* pytest, so
  a clone without it used to report "Test suite FAILS" when no test had
  run at all. Fixed: `pytest_missing()` in the checker now distinguishes
  the two, the report says NOT EXECUTED with the `pip install -e '.[dev]'`
  fix, and pytest is declared as a dev extra in `pyproject.toml`. The
  README no longer claims "no dependencies" while running pytest.
- **Unauthorised** — Causation has no auth layer (local library), so there
  is nothing to test yet. Flagged, not faked.
- **Concurrent/conflict** — `Vault` is not documented thread-safe.
  No test claims otherwise. Flagged, not faked.
- **Coverage %** — unknown until coverage.py is added. Not quoted.

Usage: `python scripts/independent_check.py --root . --src src --tests tests`
Works on any Python repo: `--root /path/to/repo`.
