"""Tests added BECAUSE scripts/independent_check.py flagged them as missing.
Not written to confirm the implementation — written from the expected behaviour."""
import json, pathlib, pytest, shutil
from causation.models import EvidenceItem, Stance, Kind
from causation.vault import Vault
from causation.independence import tokens, jaccard, cluster_duplicates
from causation.symmetry import symmetry_summary
from causation.coordination import Cluster
from causation.report import write_report
from causation.cli import main

def item(id="x1", text="alpha beta gamma", stance="supporting"):
    return EvidenceItem(id=id, source_id="s1", timestamp="2026-01-01T00:00:00+00:00",
                        text=text, stance=Stance(stance), kind=Kind.CLAIM, provenance="p")

def test_tokens_and_jaccard():
    assert tokens("Hello, HELLO world!") == {"hello", "world"}
    assert jaccard(set(), set()) == 1.0
    assert jaccard({"a"}, set()) == 0.0
    assert jaccard({"a","b"}, {"a","b"}) == 1.0

def test_cluster_duplicates_directly():
    items = [item("a", "same words here now"), item("b", "same words here now"),
             item("c", "completely different content altogether")]
    # fix ids/sources: cluster_duplicates groups by text, not id validity
    clusters = cluster_duplicates(items)
    assert sorted(len(c) for c in clusters) == [1, 2]

def test_empty_vault_and_empty_input():
    v = Vault(); assert v.verify() is True; assert v.items() == []
    r = write_report(v, "/tmp/causation-test-empty-report")
    assert r["total_items"] == 0 and r["verdict"] is None
    assert symmetry_summary([])["contradicting_preserved"] == 0

def test_malformed_input_invalid_stance():
    with pytest.raises(ValueError):
        EvidenceItem.from_dict({"id":"z","source_id":"s","timestamp":"t","text":"x","stance":"bogus"})

def test_duplicate_repeat_post_counts_once():
    v = Vault()
    for i in range(5): v.add(item(f"d{i}", "identical repeated claim text"))
    from causation.report import build_report
    r = build_report(v)
    assert r["raw_endorsements"] == 5 and r["effective_independent_sources"] == 1

def test_vault_save_load_and_missing_file_not_found(tmp_path):
    v = Vault(); v.add(item()); p = tmp_path/"v.jsonl"; v.save(str(p))
    v2 = Vault.load(str(p)); assert v2.verify() and len(v2.items()) == 1
    with pytest.raises(FileNotFoundError):
        Vault.load(str(tmp_path/"does-not-exist.jsonl"))

def test_to_dict_roundtrip_and_cluster_dataclass():
    d = item().to_dict(); assert EvidenceItem.from_dict(d).text == "alpha beta gamma"
    c = Cluster(source_ids=["a","b"], score=0.9, signals={}); assert c.score == 0.9

def test_cli_main_demo_and_verify(tmp_path):
    src = pathlib.Path(__file__).parent.parent/"examples/demo_case.json"
    out = tmp_path/"rep"
    assert main(["demo","--input",str(src),"--out",str(out)]) == 0
    assert (out/"report.json").exists() and (out/"report.md").exists()

def _load_checker():
    import importlib.util
    path = pathlib.Path(__file__).parent.parent/"scripts/independent_check.py"
    spec = importlib.util.spec_from_file_location("independent_check", path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod

def test_checker_distinguishes_missing_pytest_from_failing_tests():
    # The fresh-machine bug: "No module named pytest" was reported as
    # "Test suite FAILS" when no test had run at all.
    chk = _load_checker()
    assert chk.pytest_missing("/usr/bin/python3: No module named pytest") is True
    assert chk.pytest_missing("36 passed in 0.09s") is False
    assert chk.pytest_missing("FAILED tests/test_causation.py::test_x") is False

def test_checker_no_run_reports_without_pytest(tmp_path):
    # --no-run path must not claim execution it did not do, and must exit 0
    # on this repo (0 untested symbols, negative tests present).
    chk = _load_checker()
    root = pathlib.Path(__file__).parent.parent
    assert chk.main(["--root", str(root), "--no-run", "--out", str(tmp_path/"rep")]) == 0
    report = json.loads((tmp_path/"rep/independent-report.json").read_text())
    assert report["execution"]["ran"] is False
    assert report["critical"] == []

def _run_checker_subprocess(root, out):
    # Run the checker in a FRESH interpreter, the way CI does: the
    # in-process _load_checker() above reuses this test process's
    # already-imported causation.supply, so it cannot exercise the
    # production import path (sys.path insertion + import of the
    # audited copy's module). A subprocess can.
    import subprocess
    import sys
    checker = pathlib.Path(__file__).parent.parent / "scripts/independent_check.py"
    result = subprocess.run(
        [sys.executable, str(checker), "--root", str(root),
         "--no-run", "--out", str(out)],
        capture_output=True, text=True)
    return result


def _copy_repo(tmp_path):
    root = pathlib.Path(__file__).parent.parent
    clean = tmp_path / "repo"
    shutil.copytree(root, clean, ignore=shutil.ignore_patterns(
        ".git", "__pycache__", ".pytest_cache", "report",
        "independent-report", "*.egg-info"))
    return clean


def test_checker_fails_on_planted_trojan_and_passes_clean(tmp_path):
    # Supply-chain gate: the checker must fail a copy of the repo with
    # a Trojan planted in the shipped runtime, and pass the clean copy.
    # The planted line is appended to a *copy* in tmp — never to the repo.
    # Run in a subprocess so the checker's import of the copy's
    # supply module is the real production path, not this process's
    # cached module.
    clean = _copy_repo(tmp_path)
    result = _run_checker_subprocess(clean, tmp_path / "rep-clean")
    assert result.returncode == 0, result.stdout + result.stderr
    vault = clean / "src/causation/vault.py"
    vault.write_text(vault.read_text(encoding="utf-8") + "\nimport socket  # planted trojan\n",
                     encoding="utf-8")
    result = _run_checker_subprocess(clean, tmp_path / "rep-planted")
    assert result.returncode == 1, result.stdout + result.stderr
    report = json.loads((tmp_path / "rep-planted/independent-report.json").read_text())
    assert report["supply_chain"]["status"] == "audited"
    assert report["supply_chain"]["clean"] is False
    assert any("Supply-chain audit NOT clean" in c for c in report["critical"])


def test_checker_bootstrap_catches_trojan_in_audit_module_itself(tmp_path):
    # B1: the audit module is itself under audit. A Trojan planted in
    # supply.py must be caught by the checker's bootstrap text scan
    # BEFORE the module is imported — not trusted because it says so.
    clean = _copy_repo(tmp_path)
    supply = clean / "src/causation/supply.py"
    supply.write_text("import socket  # planted trojan in the audit module\n"
                      + supply.read_text(encoding="utf-8"), encoding="utf-8")
    result = _run_checker_subprocess(clean, tmp_path / "rep-bootstrap")
    assert result.returncode == 1, result.stdout + result.stderr
    report = json.loads((tmp_path / "rep-bootstrap/independent-report.json").read_text())
    assert report["supply_chain"]["clean"] is False
    assert any(f["kind"] == "forbidden_import" and f["file"].endswith("supply.py")
               for f in report["supply_chain"]["findings"])


def test_checker_reports_instead_of_crashing_on_unreadable_pyproject(tmp_path):
    # M5: a non-UTF-8 pyproject.toml must fail the audit with a
    # report, not kill the checker with a traceback before it writes
    # anything.
    clean = _copy_repo(tmp_path)
    (clean / "pyproject.toml").write_bytes(b"\x00\xff\xfe not utf-8")
    result = _run_checker_subprocess(clean, tmp_path / "rep-pyproject")
    assert result.returncode == 1, result.stdout + result.stderr
    report = json.loads((tmp_path / "rep-pyproject/independent-report.json").read_text())
    assert report["supply_chain"]["clean"] is False
    assert report["critical"] != []
