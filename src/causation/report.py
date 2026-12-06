from __future__ import annotations
import json, pathlib
from .vault import Vault
from .independence import cluster_duplicates, effective_independent_sources
from .coordination import detect_coordination
from .symmetry import symmetry_summary
from .legal import legal_report
from .preservation import preservation_report
from .models import Stance

def build_report(vault: Vault, intake_brief: dict | None = None) -> dict:
    items = vault.items()
    endorsing = [i for i in items if i.stance == Stance.SUPPORTING]
    clusters = detect_coordination(items)
    return {
        "vault_verified": vault.verify(),
        "total_items": len(items),
        "raw_endorsements": len(endorsing),
        "effective_independent_sources": effective_independent_sources(items),
        "duplicate_clusters": [{"size": len(c), "source_ids": sorted({i.source_id for i in c}),
                                "representative_id": c[0].id} for c in cluster_duplicates(items) if len(c)>1],
        "coordination_clusters": [{"source_ids": c.source_ids, "score": c.score, "signals": c.signals} for c in clusters],
        "symmetry": symmetry_summary(items),
        "legal": legal_report(vault),
        "preservation": preservation_report(vault),
        "intake": intake_brief,
        "chronology": [{"id": i.id, "timestamp": i.timestamp, "source_id": i.source_id, "stance": i.stance.value} for i in sorted(items, key=lambda x: x.timestamp)],
        "verdict": None,
        "verdict_note": "Causation preserves and structures evidence. It does not decide guilt or innocence.",
    }

def write_report(vault: Vault, out_dir: str, intake_brief: dict | None = None) -> dict:
    out = pathlib.Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    r = build_report(vault, intake_brief=intake_brief)
    (out/"report.json").write_text(json.dumps(r, indent=2, ensure_ascii=False))
    intake_line = ""
    if intake_brief is not None:
        intake_line = (
            f"\n- Intake best-evidence tier: **{intake_brief['best_evidence']['tier']} "
            f"({intake_brief['best_evidence']['tier_label']})**\n"
            f"- Intake self-harm flags: **{len(intake_brief['self_harm_flags'])}** — review with a lawyer, not a finding\n"
            f"- Intake: **NOT LEGAL ADVICE** — see intake brief, not this report, for the full disclaimer\n"
        )
    md = f"""# Causation — Symmetry Report

- Vault verified (hash chain intact): **{r['vault_verified']}**
- Total items preserved: **{r['total_items']}**
- Raw endorsements: **{r['raw_endorsements']}**
- Effective independent sources: **{r['effective_independent_sources']}**
- Contradicting evidence preserved: **{r['symmetry']['contradicting_preserved']}**
- Verdict issued: **NONE** — {r['verdict_note']}
{intake_line}
## Coordination clusters
{json.dumps(r['coordination_clusters'], indent=2) if r['coordination_clusters'] else 'None detected at current thresholds.'}

## Missing information
{chr(10).join('- '+m for m in r['symmetry']['missing_information']) or '- None recorded'}

## Uncertainty
{chr(10).join('- '+u for u in r['symmetry']['uncertainty']) or '- None recorded'}
"""
    (out/"report.md").write_text(md)
    return r
