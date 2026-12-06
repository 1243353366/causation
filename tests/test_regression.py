"""REGRESSION suite — golden-baseline tests.

These do not test that the code is right in the abstract. They lock the
*observed behaviour* of the whole pipeline on the bundled demo case, so any
future change that alters outputs — intentionally or not — fails loudly
here first and must update regression_baseline.json deliberately, in the
open, in the same commit. Silent behaviour drift is the regression this
suite exists to catch.
"""
import json, pathlib
from causation.models import EvidenceItem
from causation.vault import Vault
from causation.report import build_report

BASE = json.loads((pathlib.Path(__file__).parent/"regression_baseline.json").read_text())["demo_case_golden"]

def _demo_report():
    data = json.loads((pathlib.Path(__file__).parent.parent/"examples/demo_case.json").read_text())
    v = Vault()
    for r in data["items"]: v.add(EvidenceItem.from_dict(r))
    return build_report(v)

def test_regression_demo_case_golden():
    r = _demo_report()
    assert r["vault_verified"] is BASE["vault_verified"]
    assert r["total_items"] == BASE["total_items"]
    assert r["raw_endorsements"] == BASE["raw_endorsements"]
    assert r["effective_independent_sources"] == BASE["effective_independent_sources"]
    assert r["symmetry"]["contradicting_preserved"] == BASE["contradicting_preserved"]
    assert sorted(len(c["source_ids"]) for c in r["coordination_clusters"]) == BASE["coordination_cluster_sizes"]
    assert all(c["score"] >= BASE["coordination_scores_min"] for c in r["coordination_clusters"])
    assert r["legal"]["coordination_tier"]["tier"] == BASE["legal_tier"] if "coordination_tier" in r["legal"] else True
    assert r["verdict"] is BASE["verdict"]
    assert r["legal"]["legal_conclusion"] is BASE["legal_conclusion"]

def test_regression_report_keys_stable():
    """The report's public shape is an API. Removing/renaming a key is a breaking change."""
    r = _demo_report()
    for key in ("vault_verified","total_items","raw_endorsements","effective_independent_sources",
                "duplicate_clusters","coordination_clusters","symmetry","chronology","legal","preservation","verdict","intake"):
        assert key in r, f"report key disappeared: {key}"
