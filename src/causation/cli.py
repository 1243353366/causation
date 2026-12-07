from __future__ import annotations
import argparse, ast, json, pathlib, sys

# NOTE: this module deliberately imports NOTHING from the package at
# top level. The `audit` subcommand must vet the code before
# executing it, so the package modules (models, vault, report,
# intake) are imported lazily inside the branches that use them.
# Importing this module executes only stdlib code plus
# causation/__init__.py (a docstring and a version string).

# Bootstrap tripwire for the audit module (duplicated in
# scripts/independent_check.py, deliberately): the sets of dangerous
# imports / dynamic names / os attributes, checked by AST structure,
# not by text. Text matching trips on docstrings, comments, and the
# allowlist's own pinned lines, which are strings, not code. The AST
# sees only code.
_BOOTSTRAP_IMPORTS = frozenset({
    "socket", "urllib", "requests", "httpx", "ssl", "subprocess",
    "ctypes", "importlib", "os", "pickle", "marshal", "shelve", "http",
    "ftplib", "smtplib", "telnetlib", "xmlrpc", "websocket", "aiohttp",
    "asyncio", "multiprocessing", "builtins", "_socket", "_ssl", "_ctypes",
})
_BOOTSTRAP_NAMES = frozenset({
    "eval", "exec", "compile", "__import__", "getattr", "breakpoint",
    "__builtins__",
})
_BOOTSTRAP_OS_ATTRS = frozenset({
    "system", "popen", "execve", "execl", "execle", "execlp", "execv",
    "execvp", "execvpe", "spawnl", "spawnle", "spawnlp", "spawnv",
    "spawnve", "spawnvp", "spawnvpe", "fork", "posix_spawn", "posix_spawnp",
})


def _bootstrap_scan(path):
    """Scan one module file by AST structure before importing it.

    Returns a list of (kind, line) hits. Unparseable or non-UTF-8
    content is itself a hit — a module that cannot be read cannot be
    vetted. Must not import the module it vets.
    """
    try:
        tree = ast.parse(pathlib.Path(path).read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        return [("binary_file", 0)]
    except SyntaxError:
        return [("unparseable", 0)]
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in _BOOTSTRAP_IMPORTS:
                    hits.append(("forbidden_import", node.lineno))
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module and node.module.split(".")[0] in _BOOTSTRAP_IMPORTS:
                hits.append(("forbidden_import", node.lineno))
        elif isinstance(node, ast.Name) and node.id in _BOOTSTRAP_NAMES and isinstance(node.ctx, ast.Load):
            hits.append(("dynamic_code", node.lineno))
        elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id == "os" and node.attr in _BOOTSTRAP_OS_ATTRS):
            hits.append(("subprocess", node.lineno))
    return hits

def _load_items(path):
    from .models import EvidenceItem
    data = json.load(open(path))
    rows = data["items"] if isinstance(data, dict) else data
    return [EvidenceItem.from_dict(r) for r in rows]

def _vault_from(path):
    from .vault import Vault
    v = Vault()
    for it in _load_items(path): v.add(it)
    return v

def _write_intake_brief(brief, out_dir):
    out = pathlib.Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out/"intake_brief.json").write_text(json.dumps(brief, indent=2, ensure_ascii=False))
    md_lines = [
        "# Causation — Intake Brief",
        "",
        "> " + brief["disclaimer"],
        "",
        f"- Best-evidence tier: **{brief['best_evidence']['tier']} ({brief['best_evidence']['tier_label']})**",
        f"- Interview complete: **{brief['interview']['completeness']['complete']}** "
        f"({brief['interview']['completeness']['answered_count']}/{brief['interview']['completeness']['total_domains']} domains)",
        f"- Self-harm flags: **{len(brief['self_harm_flags'])}** — flags to review with a lawyer, not findings",
        "- Verdict issued: **NONE** — this brief does not assess the case.",
        "",
        "## Missing information",
    ]
    for m in brief["missing_information"]:
        md_lines.append(f"- {m}")
    if not brief["missing_information"]:
        md_lines.append("- None recorded")
    md_lines += ["", "## Self-harm flags"]
    for h in brief["self_harm_flags"]:
        md_lines.append(f"- {h['category']} (from {h['source']}): {h['note']}")
    if not brief["self_harm_flags"]:
        md_lines.append("- None flagged")
    (out/"intake_brief.md").write_text("\n".join(md_lines) + "\n")
    return brief

def main(argv=None):
    p = argparse.ArgumentParser(prog="causation", description="Evidence-symmetry forensics")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("ingest","analyze","demo"):
        sp = sub.add_parser(name); sp.add_argument("--input", required=True)
        sp.add_argument("--vault", default="vault.jsonl"); sp.add_argument("--out", default="report")
    pv = sub.add_parser("verify"); pv.add_argument("--vault", required=True)
    pi = sub.add_parser("intake", description="Screenshot intake: parse a screenshot record, run the agentic interview, build a lawyer-ready brief (not legal advice, no verdict)")
    pi.add_argument("--input", required=True, help="JSON with {\"screenshot\": {...}, \"answers\": {...}}")
    pi.add_argument("--out", default="report")
    pi.add_argument("--vault", default=None, help="Optional vault file to also ingest the intake answers into")
    pa = sub.add_parser("audit", description="Supply-chain audit: scan the repo for Trojanization surface (network/process/dynamic code, runtime dependencies, binary files). Exit 0 only when clean.")
    pa.add_argument("--root", default=".")
    pa.add_argument("--out", default=None, help="Optional directory to write audit.json into")
    a = p.parse_args(argv)
    if a.cmd == "verify":
        from .vault import Vault
        v = Vault.load(a.vault); ok = v.verify()
        print(f"Vault chain intact: {ok}"); return 0 if ok else 1
    if a.cmd == "audit":
        # Bootstrap tripwire: the audit module is itself under audit.
        # Its file sits next to this one, so scan it by AST structure
        # BEFORE importing it — importing executes module-level code.
        # _bootstrap_scan is deliberately duplicated from
        # scripts/independent_check.py, not imported from the module
        # it vets.
        _here = pathlib.Path(__file__).parent
        _hits = []
        for _name in ("supply.py", "__init__.py"):
            _p = _here / _name
            if _p.exists():
                _hits.extend((str(_p), kind, line) for kind, line in _bootstrap_scan(_p))
        if _hits:
            print(f"audit refused: bootstrap tripwire hit: {_hits} — do not trust this checkout",
                  file=sys.stderr)
            return 1
        from .supply import audit_repo
        try:
            result = audit_repo(a.root)
        except (FileNotFoundError, ValueError) as exc:
            print(f"audit failed: {exc}", file=sys.stderr)
            return 2
        # Recompute clean from the components; never trust the boolean
        # alone — a one-line edit flipping it is itself a finding.
        _clean = (not result["findings"] and not result["binary_files"]
                  and not result["stdlib_only"]["findings"])
        if result["clean"] != _clean:
            print("audit refused: audit module's verdict disagrees with its components",
                  file=sys.stderr)
            return 1
        if a.out:
            try:
                out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
                (out/"audit.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
            except OSError as exc:
                print(f"audit failed: cannot write --out: {exc}", file=sys.stderr)
                return 2
        print(json.dumps(result, indent=2))
        return 0 if _clean else 1
    if a.cmd == "intake":
        from .intake import build_intake_brief, intake_items_from_answers
        from .vault import Vault
        data = json.load(open(a.input))
        if not isinstance(data, dict) or "screenshot" not in data or "answers" not in data:
            print("Intake input must be a JSON object with \"screenshot\" and \"answers\" keys.", file=sys.stderr)
            return 2
        brief = build_intake_brief(data["screenshot"], data["answers"])
        _write_intake_brief(brief, a.out)
        if a.vault:
            v = Vault()
            for it in intake_items_from_answers(data["answers"], timestamp=brief["screenshot"]["captured_at"] or "2026-01-01T00:00:00+00:00"):
                v.add(it)
            v.save(a.vault)
            print(f"Intake answers ingested as {len(v.records)} vault items -> {a.vault}")
        print(json.dumps(brief, indent=2))
        return 0
    from .report import write_report
    v = _vault_from(a.input)
    if a.cmd == "ingest": v.save(a.vault); print(f"Ingested {len(v.records)} items -> {a.vault}")
    else:
        if a.cmd == "demo": v.save("report/vault.jsonl") if False else None
        r = write_report(v, a.out); print(json.dumps(r, indent=2))
    return 0

if __name__ == "__main__": sys.exit(main())
