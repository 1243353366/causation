#!/usr/bin/env python3
"""
Independent checker — NOT another AI reviewer.

Design principle (independence):
  Other reviewers *read* code and share its assumptions. This script
  *executes* behaviour, *re-derives* expectations from names/structure,
  and asks the question AI review usually skips:

      "What did we FAIL to test, and what did we ASSUME without checking?"

Checks (all deterministic, stdlib only):
  1. EXECUTION      — actually runs the test suite; a green claim is not trusted.
                      If pytest itself is missing, that is reported as
                      NOT EXECUTED — never as "tests fail".
  2. UNTESTED CODE  — every public function/class in source must be named
                      by at least one test. Untested != "looks fine".
  3. UNTESTED ASSUMPTIONS — scans source for unchecked assumptions:
                      bare except / except:pass, eval/exec, shell=True,
                      verify=False, pickle.loads, requests without timeout,
                      open() without a context manager, TODO/FIXME,
                      assert used as runtime validation.
  4. NEGATIVE TESTS — tests must refuse bad behaviour, not just accept good:
                      categories: malformed, empty, duplicate/repeat,
                      tamper/invalid, unauthorised, unavailable/timeout,
                      concurrent/conflict. Missing categories are reported.
  5. INTEGRATION    — at least one test must exercise >=2 source modules
                      together (cross-component), not only unit functions.
  6. CIRCULAR DEPS  — source modules importing each other in a cycle.
  7. COVERAGE       — if `coverage` is installed, reports real line coverage;
                      otherwise says UNKNOWN (never invents a number).

Output: JSON + Markdown report. Exit 1 if execution fails, any public
symbol is untested, or no negative tests exist at all. Otherwise exit 0
with warnings listed — warnings are the point, not a failure to hide.

Usage:
  python scripts/independent_check.py --root . --src src --tests tests --out independent-report/
  python scripts/independent_check.py --root /path/to/any/python/repo
"""
from __future__ import annotations
import argparse, ast, json, pathlib, re, subprocess, sys
from collections import defaultdict

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules", "dist", "build"}

ASSUMPTIONS = [
    ("bare_except",        r"except\s*:", "Catches everything, incl. KeyboardInterrupt — errors can vanish"),
    ("except_pass",        r"except[^\n]*:\s*\n\s*pass\b", "Failure is silently swallowed — no recovery, no log"),
    ("eval_exec",          r"\b(eval|exec)\s*\(", "Dynamic execution of data — trust-boundary risk"),
    ("shell_true",         r"shell\s*=\s*True", "Shell injection surface if any part of the command is user data"),
    ("verify_false",       r"verify\s*=\s*False", "TLS verification disabled — response is being trusted blindly"),
    ("pickle_loads",       r"pickle\.loads?\s*\(", "Unpickling untrusted data is code execution"),
    ("request_no_timeout", r"requests\.(get|post|put|delete|request)\s*\((?![^)]*timeout)", "HTTP call with no timeout — can hang forever / exhaust workers"),
    ("todo_fixme",         r"\b(TODO|FIXME|XXX|HACK)\b", "Known-unfinished assumption left in shipped code"),
    ("assert_validation",  r"^\s*assert\b", "assert disappears under python -O — not runtime validation"),
]

NEGATIVE_CATEGORIES = {
    "malformed_input":   ["malformed", "invalid", "bad_input", "garbage", "corrupt", "wrong_type", "not_a", "unparseable"],
    "empty_input":       ["empty", "no_items", "zero", "none_input", "blank"],
    "duplicate_or_repeat": ["duplicate", "repeat", "replay", "idempoten", "twice", "double"],
    "tamper_or_invalid_state": ["tamper", "modified", "forged", "broken_chain", "inconsistent", "stale"],
    "unauthorised":      ["unauthor", "permission", "forbidden", "revoked", "not_allowed", "denied"],
    "unavailable_or_timeout": ["timeout", "unavailable", "down", "missing_file", "not_found", "disconnected", "failure", "fails", "error"],
    "concurrent_or_conflict": ["concurren", "race", "parallel", "conflict", "simultaneous", "thread"],
}

def py_files(base: pathlib.Path):
    if not base.exists(): return []
    return [p for p in base.rglob("*.py") if not (set(p.parts) & SKIP_DIRS)]

def public_symbols(tree: ast.AST):
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not node.name.startswith("_"): out.append(node.name)
    return out

def find_src_root(root: pathlib.Path, src_arg: str | None):
    if src_arg: return root / src_arg
    for cand in ("src", "app", "lib"):
        if (root / cand).exists():
            # if src/ is a layout dir, descend into the package(s) inside it
            return root / cand
    return root

def pytest_missing(output: str) -> bool:
    """True when pytest itself is absent, as opposed to tests failing.

    A fresh clone has no pytest (it is not stdlib), so `python -m pytest`
    exits non-zero with "No module named pytest". That must never be
    reported as "Test suite FAILS" — no test ran at all. This is the
    checker applying its own rule to itself: an untested assumption
    ("pytest is installed") must be named, not silently shared.
    """
    return "No module named pytest" in output


def main(argv=None):
    ap = argparse.ArgumentParser(description="Independent checker: what was NOT tested, what was ASSUMED")
    ap.add_argument("--root", default=".")
    ap.add_argument("--src", default=None, help="source dir relative to root (default: auto)")
    ap.add_argument("--tests", default="tests")
    ap.add_argument("--out", default="independent-report")
    ap.add_argument("--no-run", action="store_true", help="skip executing the test suite")
    a = ap.parse_args(argv)
    root = pathlib.Path(a.root).resolve()
    src_root = find_src_root(root, a.src)
    test_root = root / a.tests

    src_files = [p for p in py_files(src_root) if "test" not in p.name]
    test_files = py_files(test_root) if test_root.exists() else []
    test_text = "\n".join(p.read_text(errors="ignore") for p in test_files)
    test_text_low = test_text.lower()

    # --- 2. untested public symbols -------------------------------------
    untested, tested_count, total_symbols = [], 0, 0
    module_imports: dict[str, set[str]] = {}
    for p in src_files:
        try: tree = ast.parse(p.read_text(errors="ignore"))
        except SyntaxError as e:
            untested.append({"symbol": f"<syntax error in {p.name}>", "file": str(p.relative_to(root)), "line": getattr(e, "lineno", 0)})
            continue
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module: mods.add(node.module.split(".")[-1])
            if isinstance(node, ast.Import):
                for n in node.names: mods.add(n.name.split(".")[-1])
        module_imports[p.stem] = mods
        for sym in public_symbols(tree):
            total_symbols += 1
            if re.search(rf"\b{re.escape(sym)}\b", test_text): tested_count += 1
            else: untested.append({"symbol": sym, "file": str(p.relative_to(root))})

    # --- 3. assumption scan ---------------------------------------------
    findings = []
    for p in src_files:
        text = p.read_text(errors="ignore")
        for kind, pat, why in ASSUMPTIONS:
            for m in re.finditer(pat, text, re.M):
                findings.append({"kind": kind, "file": str(p.relative_to(root)),
                                 "line": text[:m.start()].count("\n") + 1, "why": why})

    # --- 4. negative test categories -------------------------------------
    neg_present, neg_missing = [], []
    for cat, keys in NEGATIVE_CATEGORIES.items():
        (neg_present if any(k in test_text_low for k in keys) else neg_missing).append(cat)

    # --- 5. integration tests --------------------------------------------
    integration_tests = []
    src_stems = {p.stem for p in src_files}
    for p in test_files:
        try: tree = ast.parse(p.read_text(errors="ignore"))
        except SyntaxError: continue
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported |= {node.module.split(".")[-1]} & src_stems
            if isinstance(node, ast.Import):
                imported |= {n.name.split(".")[-1] for n in node.names} & src_stems
        if len(imported) >= 2: integration_tests.append({"file": str(p.relative_to(root)), "modules": sorted(imported)})

    # --- 6. circular imports (simple cycle check on module graph) --------
    cycles = []
    graph = {k: (v & set(module_imports)) - {k} for k, v in module_imports.items()}
    def dfs(start, node, path, seen):
        for nxt in graph.get(node, []):
            if nxt == start and len(path) >= 2: cycles.append(path + [start])
            elif nxt not in seen and len(path) < 6:
                seen.add(nxt); dfs(start, nxt, path + [nxt], seen); seen.discard(nxt)
    for s in graph: dfs(s, s, [s], {s})

    # --- 0. supply-chain audit (runs FIRST: vet before executing) ---------
    # The shipped runtime must never touch the network, spawn a process,
    # execute dynamic code, read secrets, or unpickle data, and must be
    # stdlib-only with no binary files. causation.supply does the scan;
    # this checker only reports it. On a repo without that module the
    # audit is skipped honestly (a warning), never silently passed.
    #
    # Two trust rules, because the audit module is itself under audit:
    # (1) scan supply.py and __init__.py by AST structure before
    # importing anything — importing executes module-level code, so
    # a trojan there would run before the audit looked at it. Text
    # matching is wrong here: it trips on docstrings, comments, and
    # the allowlist's own pinned lines, which are strings, not code.
    # The AST sees only code. This set is deliberately duplicated in
    # src/causation/cli.py, not imported from the module it vets.
    # (2) never trust the audit's own `clean` boolean — recompute it
    # from the returned components. A one-line edit that flips the
    # verdict is itself a finding. An audit that raises is a failure
    # with a report, not a traceback.
    _BOOTSTRAP_IMPORTS = {"socket", "urllib", "requests", "httpx", "ssl",
                          "subprocess", "ctypes", "importlib", "os", "pickle",
                          "marshal", "shelve", "http", "ftplib", "smtplib",
                          "telnetlib", "xmlrpc", "websocket", "aiohttp",
                          "asyncio", "multiprocessing", "builtins",
                          "_socket", "_ssl", "_ctypes"}
    _BOOTSTRAP_NAMES = {"eval", "exec", "compile", "__import__", "getattr",
                        "breakpoint", "__builtins__"}
    _BOOTSTRAP_OS_ATTRS = {"system", "popen", "execve", "execl", "execle",
                           "execlp", "execv", "execvp", "execvpe", "spawnl",
                           "spawnle", "spawnlp", "spawnv", "spawnve",
                           "spawnvp", "spawnvpe", "fork", "posix_spawn",
                           "posix_spawnp"}

    def _bootstrap_scan(path):
        try:
            _tree = ast.parse(path.read_text(encoding="utf-8"))
        except UnicodeDecodeError:
            return [{"kind": "binary_file", "file": str(path), "line": 0,
                     "line_text": "", "why": "Audit module is not valid UTF-8 — cannot be vetted."}]
        except SyntaxError as exc:
            return [{"kind": "unparseable", "file": str(path), "line": exc.lineno or 0,
                     "line_text": "", "why": f"Audit module does not parse ({exc.msg}) — cannot be vetted."}]
        _out = []
        for _node in ast.walk(_tree):
            if isinstance(_node, ast.Import):
                for _alias in _node.names:
                    if _alias.name.split(".")[0] in _BOOTSTRAP_IMPORTS:
                        _out.append({"kind": "forbidden_import", "file": str(path), "line": _node.lineno,
                                     "line_text": "", "why": f"Import of {_alias.name!r} in the audit module itself."})
            elif isinstance(_node, ast.ImportFrom):
                if _node.level == 0 and _node.module and _node.module.split(".")[0] in _BOOTSTRAP_IMPORTS:
                    _out.append({"kind": "forbidden_import", "file": str(path), "line": _node.lineno,
                                 "line_text": "", "why": f"Import of {_node.module!r} in the audit module itself."})
            elif isinstance(_node, ast.Name) and _node.id in _BOOTSTRAP_NAMES and isinstance(_node.ctx, ast.Load):
                _out.append({"kind": "dynamic_code", "file": str(path), "line": _node.lineno,
                             "line_text": "", "why": f"Dynamic name {_node.id!r} in the audit module itself."})
            elif (isinstance(_node, ast.Attribute) and isinstance(_node.value, ast.Name)
                    and _node.value.id == "os" and _node.attr in _BOOTSTRAP_OS_ATTRS):
                _out.append({"kind": "subprocess", "file": str(path), "line": _node.lineno,
                             "line_text": "", "why": f"Dangerous os attribute {_node.attr!r} in the audit module itself."})
        return _out

    supply = {"status": "unavailable", "clean": None, "findings": [],
              "binary_files": [], "stdlib_findings": [],
              "note": "causation.supply not importable — supply audit skipped"}
    _bootstrap_findings = []
    for _name in ("supply.py", "__init__.py"):
        _p = src_root / "causation" / _name
        if _p.exists():
            _bootstrap_findings.extend(_bootstrap_scan(_p))
    if _bootstrap_findings:
        supply = {"status": "audited", "clean": False, "findings": _bootstrap_findings,
                  "binary_files": [], "stdlib_findings": [], "allowed_findings": [],
                  "note": "Audit module fails its own bootstrap scan — it was not imported."}
    else:
        _inserted = False
        try:
            if str(src_root) not in sys.path:
                sys.path.insert(0, str(src_root))
                _inserted = True
            from causation.supply import audit_repo as _audit_repo
            _res = _audit_repo(root)
            _recomputed = (not _res["findings"] and not _res["binary_files"]
                           and not _res["stdlib_only"]["findings"])
            _findings = list(_res["findings"])
            if _res["clean"] != _recomputed:
                _findings.append({"kind": "audit_verdict_mismatch", "file": "src/causation/supply.py",
                                  "line": 0, "line_text": "",
                                  "why": "Audit module's own verdict disagrees with its components — the module may be tampered with."})
                _recomputed = False
            supply = {"status": "audited", "clean": _recomputed,
                      "findings": _findings, "binary_files": _res["binary_files"],
                      "stdlib_findings": _res["stdlib_only"]["findings"],
                      "allowed_findings": _res["allowed_findings"],
                      "note": _res["note"]}
        except ImportError:
            pass
        except Exception as exc:
            supply = {"status": "failed", "clean": False,
                      "findings": [{"kind": "audit_error", "file": "src/causation/supply.py", "line": 0,
                                    "line_text": "", "why": f"Audit raised {exc!r} — treated as failed, not passed."}],
                      "binary_files": [], "stdlib_findings": [], "allowed_findings": [],
                      "note": "Supply-chain audit failed with an error — see findings."}
        finally:
            if _inserted:
                sys.path.remove(str(src_root))

    # --- 1. execution ------------------------------------------------------
    # Runs AFTER the supply-chain audit above, so a dirty audit is
    # reported before any test code (which imports src/) executes.
    # pytest is a dev dependency, not stdlib: a fresh machine may not have
    # it. Missing pytest => NOT EXECUTED (critical, but honestly labelled),
    # never "tests fail" — no test ran.
    execution = {"ran": False, "passed": None, "summary": "not run (--no-run)"}
    pytest_not_installed = False
    if not a.no_run and test_files:
        cmd = [sys.executable, "-m", "pytest", "-q", str(test_root)]
        r = subprocess.run(cmd, cwd=root, capture_output=True, text=True,
                           env={"PATH": "/usr/bin:/bin:/usr/local/bin", "PYTHONPATH": str(src_root), "HOME": str(pathlib.Path.home())})
        combined = (r.stdout + r.stderr).strip()
        pytest_not_installed = pytest_missing(combined)
        if pytest_not_installed:
            execution = {"ran": False, "passed": None,
                         "summary": "pytest NOT installed — suite NOT executed (pip install -e '.[dev]')",
                         "command": " ".join(cmd)}
        else:
            execution = {"ran": True, "passed": r.returncode == 0,
                         "summary": combined.splitlines()[-1] if combined else "",
                         "command": " ".join(cmd)}

    # --- 7. coverage: honest UNKNOWN if unavailable -----------------------
    coverage = {"status": "unknown", "note": "coverage.py not available — line coverage NOT claimed"}
    chk = subprocess.run([sys.executable, "-m", "coverage", "--version"], capture_output=True, text=True)
    if chk.returncode == 0: coverage = {"status": "available", "note": "run: coverage run -m pytest && coverage report"}

    critical = []
    if pytest_not_installed:
        critical.append("Test suite was NOT executed — pytest is not installed (pip install -e '.[dev]')")
    elif execution["ran"] and not execution["passed"]: critical.append("Test suite FAILS when actually executed")
    if untested: critical.append(f"{len(untested)} public symbol(s) never named by any test")
    if not neg_present: critical.append("No negative tests at all — suite only checks that things work")
    if supply["status"] in ("audited", "failed") and not supply["clean"]:
        critical.append(
            f"Supply-chain audit NOT clean: {len(supply['findings'])} blocked finding(s), "
            f"{len(supply['binary_files'])} binary file(s), "
            f"{len(supply['stdlib_findings'])} stdlib finding(s) — see docs/SUPPLY_CHAIN.md")
    warnings = []
    if neg_missing: warnings.append(f"Negative-test categories missing: {', '.join(neg_missing)}")
    if findings: warnings.append(f"{len(findings)} unchecked-assumption finding(s) in source")
    if not integration_tests: warnings.append("No integration test exercises >=2 source modules together")
    if cycles: warnings.append(f"Circular import cycle(s): {cycles}")
    if coverage["status"] == "unknown": warnings.append("Line coverage unknown (coverage.py missing) — do not quote a coverage %")
    if supply["status"] == "unavailable": warnings.append("Supply-chain audit unavailable (causation.supply not importable) — Trojanization surface NOT checked")

    report = {
        "root": str(root),
        "execution": execution,
        "symbols": {"total_public": total_symbols, "named_by_a_test": tested_count, "untested": untested},
        "assumption_findings": findings,
        "negative_tests": {"present_categories": neg_present, "missing_categories": neg_missing},
        "integration_tests": integration_tests,
        "circular_imports": cycles,
        "coverage": coverage,
        "supply_chain": supply,
        "critical": critical, "warnings": warnings,
        "principle": "This report is a hypothesis list, not proof of correctness. Execution + independent tests + human review are separate layers.",
    }
    out = root / a.out; out.mkdir(parents=True, exist_ok=True)
    (out / "independent-report.json").write_text(json.dumps(report, indent=2))
    md = [f"# Independent Check — {root.name}", "",
          f"- Tests executed: **{execution['ran']}** — passed: **{execution['passed']}** ({execution['summary']})",
          f"- Public symbols: **{total_symbols}**, named by a test: **{tested_count}**, untested: **{len(untested)}**",
          f"- Assumption findings: **{len(findings)}**",
          f"- Negative categories present: **{', '.join(neg_present) or 'NONE'}**",
          f"- Negative categories MISSING: **{', '.join(neg_missing) or 'none'}**",
          f"- Integration tests: **{len(integration_tests)}**",
          f"- Coverage: **{coverage['status']}** — {coverage['note']}",
          f"- Supply-chain audit: **{supply['status']}** — clean: **{supply['clean']}** "
          f"({len(supply['findings'])} blocked finding(s), {len(supply['binary_files'])} binary file(s), "
          f"{len(supply['stdlib_findings'])} stdlib finding(s))", "",
          "## Critical", *([f"- {c}" for c in critical] or ["- none"]), "",
          "## Warnings — what was NOT checked", *([f"- {w}" for w in warnings] or ["- none"]), "",
          "## Untested public symbols", *([f"- `{u['symbol']}` in {u['file']}" for u in untested] or ["- none"]), "",
          "## Assumption findings", *([f"- `{f_['kind']}` {f_['file']}:{f_['line']} — {f_['why']}" for f_ in findings] or ["- none"]), "",
          "> " + report["principle"]]
    (out / "independent-report.md").write_text("\n".join(md))
    print("\n".join(md))
    return 1 if critical else 0

if __name__ == "__main__":
    sys.exit(main())
