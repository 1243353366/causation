import json, pathlib
from causation.models import EvidenceItem
from causation.vault import Vault
from causation.independence import effective_independent_sources
from causation.coordination import detect_coordination
from causation.report import build_report

def load_demo():
    data = json.loads((pathlib.Path(__file__).parent.parent/"examples/demo_case.json").read_text())
    return [EvidenceItem.from_dict(r) for r in data["items"]]

def test_vault_chain_and_tamper():
    v = Vault()
    for it in load_demo(): v.add(it)
    assert v.verify()
    v.records[0]["item"]["text"] = "tampered"
    assert not v.verify()

def test_raw_vs_effective():
    items = load_demo(); v = Vault()
    for it in items: v.add(it)
    r = build_report(v)
    assert r["raw_endorsements"] == 13
    assert r["effective_independent_sources"] < r["raw_endorsements"]
    assert r["effective_independent_sources"] == 5

def test_coordination_finds_amplifier_cluster():
    clusters = detect_coordination(load_demo())
    assert len(clusters) == 1
    assert len(clusters[0].source_ids) == 10  # 1 core accuser + 9 amplifiers
    assert clusters[0].score >= 0.80

def test_symmetry_preserves_contradiction_and_no_verdict():
    v = Vault()
    for it in load_demo(): v.add(it)
    r = build_report(v)
    assert r["symmetry"]["contradicting_preserved"] == 1
    assert r["verdict"] is None
