from __future__ import annotations
import argparse, json, pathlib, sys
from .models import EvidenceItem
from .vault import Vault
from .report import write_report, build_report
from .intake import build_intake_brief, intake_items_from_answers

def _load_items(path):
    data = json.load(open(path))
    rows = data["items"] if isinstance(data, dict) else data
    return [EvidenceItem.from_dict(r) for r in rows]

def _vault_from(path):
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
    a = p.parse_args(argv)
    if a.cmd == "verify":
        v = Vault.load(a.vault); ok = v.verify()
        print(f"Vault chain intact: {ok}"); return 0 if ok else 1
    if a.cmd == "intake":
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
    v = _vault_from(a.input)
    if a.cmd == "ingest": v.save(a.vault); print(f"Ingested {len(v.records)} items -> {a.vault}")
    else:
        if a.cmd == "demo": v.save("report/vault.jsonl") if False else None
        r = write_report(v, a.out); print(json.dumps(r, indent=2))
    return 0

if __name__ == "__main__": sys.exit(main())
