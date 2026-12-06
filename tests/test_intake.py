"""Screenshot intake tests — written from docs/INTAKE.md, not from the
implementation: a screenshot is secondary evidence, the interview must
ask for the other side and for the user's own contribution, a flag is
never a finding, and no brief ever issues a verdict or gives advice."""
import json

import pytest

from causation.intake import (
    DISCLAIMER,
    INTERVIEW_DOMAINS,
    INTERVIEW_QUESTIONS,
    KNOWLEDGE_BASE,
    SELF_HARM_MARKERS,
    best_evidence_check,
    build_intake_brief,
    intake_items_from_answers,
    interview_completeness,
    knowledge_lookup,
    next_interview_question,
    parse_screenshot,
    self_harm_flags,
)
from causation.cli import main
from causation.models import Stance
from causation.report import build_report, write_report
from causation.vault import Vault


def full_screenshot():
    return {
        "filename": "thread.png",
        "file_hash": "a" * 64,
        "transcribed_text": '@alex said "I never sent that message" — see https://example.com/post/1',
        "source_platform": "group chat",
        "source_url": "https://example.com/post/1",
        "captured_at": "2026-01-02T10:00:00+00:00",
        "is_cropped": False,
        "has_metadata": True,
        "original_available": True,
        "full_context": True,
    }


def full_answers():
    return {
        "user_version": "Alex denied sending a message I saw him send on Monday.",
        "own_contribution": "I replied angrily in the group.",
        "other_side_version": "Alex says the message was faked.",
        "witnesses": "Sam saw the original on Monday; Priya only heard about it afterwards.",
        "optics": "To a stranger it looks unclear, with the original missing.",
    }


# --- parse_screenshot -------------------------------------------------------

def test_parse_screenshot_extracts_text_mentions_and_urls():
    parsed = parse_screenshot(full_screenshot())
    assert parsed["word_count"] > 0
    assert "@alex" in parsed["mentions"]
    assert "https://example.com/post/1" in parsed["urls_in_text"]
    assert parsed["flags"] == []
    assert "does not perform OCR" in parsed["ocr_note"]


def test_parse_screenshot_flags_cropped_no_metadata_no_original():
    rec = full_screenshot()
    rec.update(is_cropped=True, has_metadata=False, original_available=False,
               full_context=False, source_url="", file_hash="")
    parsed = parse_screenshot(rec)
    assert "cropped" in parsed["flags"]
    assert "no_metadata" in parsed["flags"]
    assert "no_original_available" in parsed["flags"]
    assert "excerpt_only" in parsed["flags"]
    assert "no_source_url" in parsed["flags"]
    assert "no_file_hash" in parsed["flags"]


def test_parse_screenshot_empty_record_is_valid_but_flagged():
    parsed = parse_screenshot({})
    assert parsed["text"] == ""
    assert parsed["word_count"] == 0
    assert "no_text_supplied" in parsed["flags"]
    assert parsed["uncertainty"]


def test_parse_screenshot_malformed_input_raises():
    with pytest.raises(ValueError):
        parse_screenshot("not a dict")
    with pytest.raises(ValueError):
        parse_screenshot(None)


def test_parse_screenshot_accepts_text_alias_and_sha256_alias():
    parsed = parse_screenshot({"text": "hello", "sha256": "b" * 64})
    assert parsed["text"] == "hello"
    assert parsed["file_hash"] == "b" * 64


# --- interview: next question + completeness --------------------------------

def test_next_interview_question_asks_in_fixed_order():
    assert next_interview_question({})["domain"] == "user_version"
    assert next_interview_question({"user_version": "x"})["domain"] == "own_contribution"
    partial = {"user_version": "x", "own_contribution": "y", "other_side_version": "z"}
    assert next_interview_question(partial)["domain"] == "witnesses"
    assert next_interview_question(full_answers()) is None


def test_next_interview_question_text_matches_domain():
    q = next_interview_question({})
    assert q["question"] == INTERVIEW_QUESTIONS["user_version"]
    assert set(INTERVIEW_QUESTIONS) == set(INTERVIEW_DOMAINS)


def test_next_interview_question_malformed_input_raises():
    with pytest.raises(ValueError):
        next_interview_question("not a dict")


def test_interview_completeness_counts_and_lists_missing():
    result = interview_completeness({"user_version": "x", "optics": "  "})
    assert result["answered"] == ["user_version"]
    assert "optics" in result["missing"]
    assert result["answered_count"] == 1
    assert result["total_domains"] == 5
    assert result["complete"] is False
    assert "does not mean" in result["note"]


def test_interview_completeness_full_answers():
    result = interview_completeness(full_answers())
    assert result["complete"] is True
    assert result["missing"] == []


def test_interview_completeness_malformed_input_raises():
    with pytest.raises(ValueError):
        interview_completeness([])


# --- best evidence ----------------------------------------------------------

def test_best_evidence_tier_0_empty_record():
    parsed = parse_screenshot({})
    result = best_evidence_check(parsed)
    assert result["tier"] == 0
    assert result["legal_conclusion"] is None
    assert result["is_legal_advice"] is False


def test_best_evidence_tier_1_screenshot_only():
    rec = full_screenshot()
    rec.update(original_available=False, has_metadata=False, is_cropped=True, full_context=False)
    result = best_evidence_check(parse_screenshot(rec))
    assert result["tier"] == 1
    assert result["checks"]["original_available"] is False
    assert result["completeness_flag"] is True


def test_best_evidence_tier_2_original_available():
    rec = full_screenshot()
    rec.update(has_metadata=False, is_cropped=True, full_context=False)
    result = best_evidence_check(parse_screenshot(rec))
    assert result["tier"] == 2


def test_best_evidence_tier_3_full_original():
    result = best_evidence_check(parse_screenshot(full_screenshot()))
    assert result["tier"] == 3
    assert result["completeness_flag"] is False


def test_best_evidence_hearsay_flag_is_review_not_finding():
    parsed = parse_screenshot(full_screenshot())
    result = best_evidence_check(parsed)
    assert result["hearsay_flag"] is True
    assert "Not a finding" in result["hearsay_note"]
    clean = parse_screenshot({"transcribed_text": "A photo of a car.", "file_hash": "c" * 64})
    assert best_evidence_check(clean)["hearsay_flag"] is False


def test_best_evidence_malformed_input_raises():
    with pytest.raises(ValueError):
        best_evidence_check("not a dict")
    with pytest.raises(ValueError):
        best_evidence_check(None)


# --- self-harm flags ----------------------------------------------------------

def test_self_harm_flags_each_category():
    answers = {
        "user_version": "I deleted the messages and edited the screenshot.",
        "own_contribution": "I told the witness what to say and posted about it publicly.",
        "other_side_version": "I admitted in writing that I did it, then I threatened them.",
        "witnesses": "I destroyed the notes and withheld evidence.",
        "optics": "It looks bad.",
    }
    flags = self_harm_flags(answers)
    cats = {f["category"] for f in flags}
    assert "deleted_or_edited_evidence" in cats
    assert "contacted_witness" in cats
    assert "posted_publicly" in cats
    assert "admission_in_writing" in cats
    assert "threat_or_retaliation" in cats
    assert "withheld_or_destroyed" in cats
    assert all(f["severity"] == "review_with_lawyer" for f in flags)
    assert all(f["is_finding"] is False for f in flags)


def test_self_harm_flags_clean_answers_none():
    assert self_harm_flags(full_answers()) == []
    assert self_harm_flags({}, "") == []


def test_self_harm_flags_records_source_and_marker():
    flags = self_harm_flags({"own_contribution": "I deleted the messages."})
    assert len(flags) == 1
    assert flags[0]["source"] == "own_contribution"
    assert "deleted" in flags[0]["marker"]
    assert "lawyer" in flags[0]["note"]


def test_self_harm_flags_from_screenshot_text():
    flags = self_harm_flags({}, "I posted the screenshot online yesterday.")
    assert any(f["category"] == "posted_publicly" and f["source"] == "screenshot_text" for f in flags)


def test_self_harm_flags_duplicate_same_category_same_source_once():
    # Same marker twice in one answer: one flag, not a duplicate/repeat.
    flags = self_harm_flags({"user_version": "I deleted the messages. I deleted the messages again."})
    assert len([f for f in flags if f["category"] == "deleted_or_edited_evidence"]) == 1


def test_self_harm_flags_malformed_input_raises():
    with pytest.raises(ValueError):
        self_harm_flags("not a dict")


def test_self_harm_markers_cover_all_note_categories():
    assert set(SELF_HARM_MARKERS) == {
        "deleted_or_edited_evidence", "contacted_witness", "posted_publicly",
        "admission_in_writing", "threat_or_retaliation", "withheld_or_destroyed",
    }


# --- knowledge base -----------------------------------------------------------

def test_knowledge_lookup_civil_criminal_and_evidence():
    assert any(e["id"] == "defamation_elements" for e in knowledge_lookup("defamation"))
    assert any(e["id"] == "obstruction_witness_tampering" for e in knowledge_lookup("witness tampering"))
    assert any(e["id"] == "best_evidence_fre_1002" for e in knowledge_lookup("best evidence"))
    assert any(e["area"] == "criminal" for e in knowledge_lookup("harassment"))
    assert any(e["area"] == "civil" for e in knowledge_lookup("conspiracy"))


def test_knowledge_lookup_blank_and_no_match_return_empty():
    assert knowledge_lookup("") == []
    assert knowledge_lookup("   ") == []
    assert knowledge_lookup("nonexistent topic xyz") == []


def test_knowledge_base_never_legal_advice():
    assert KNOWLEDGE_BASE
    assert all(e["is_legal_advice"] is False for e in KNOWLEDGE_BASE)
    assert all(e["rules_referenced"] for e in KNOWLEDGE_BASE)
    assert all(e["uncertainty"] for e in KNOWLEDGE_BASE)
    areas = {e["area"] for e in KNOWLEDGE_BASE}
    assert "civil" in areas and "criminal" in areas and "evidence" in areas


# --- vault items from answers ---------------------------------------------------

def test_intake_items_preserve_symmetry():
    items = intake_items_from_answers(full_answers())
    assert len(items) == 5
    by_id = {it.id: it for it in items}
    assert by_id["intake-user-version"].stance == Stance.SUPPORTING
    assert by_id["intake-own-contribution"].stance == Stance.CONTRADICTING
    assert by_id["intake-other-side-version"].stance == Stance.CONTRADICTING
    assert by_id["intake-witnesses"].stance == Stance.NEUTRAL
    assert all("unverified" in it.uncertainty for it in items)


def test_intake_items_blank_answers_skipped_and_empty_is_empty():
    assert intake_items_from_answers({}) == []
    items = intake_items_from_answers({"user_version": "x", "optics": ""})
    assert len(items) == 1 and items[0].id == "intake-user-version"


def test_intake_items_malformed_input_raises():
    with pytest.raises(ValueError):
        intake_items_from_answers("not a dict")


def test_intake_items_tamper_breaks_vault_chain():
    # Tamper / invalid-state integration: items go into the vault, and a
    # later edit to a vault record must break verification.
    v = Vault()
    for it in intake_items_from_answers(full_answers()):
        v.add(it)
    assert v.verify() is True
    v.records[0]["item"]["text"] = "forged replacement text"
    assert v.verify() is False


# --- build_intake_brief ---------------------------------------------------------

def test_build_intake_brief_full_case_no_verdict_no_advice():
    brief = build_intake_brief(full_screenshot(), full_answers())
    assert brief["verdict"] is None
    assert brief["legal_conclusion"] is None
    assert brief["advice"] is None
    assert brief["filing_recommendation"] is None
    assert brief["not_legal_advice"] is True
    assert "NOT LEGAL ADVICE" in brief["disclaimer"]
    assert brief["best_evidence"]["tier"] == 3
    assert brief["interview"]["completeness"]["complete"] is True
    assert brief["lawyer_brief"]["user_version"] == full_answers()["user_version"]
    assert brief["lawyer_brief"]["other_side_version"] == full_answers()["other_side_version"]
    assert len(brief["vault_items"]) == 5


def test_build_intake_brief_empty_case_tier_0_and_missing_listed():
    brief = build_intake_brief({}, {})
    assert brief["best_evidence"]["tier"] == 0
    assert brief["self_harm_flags"] == []
    assert brief["interview"]["completeness"]["complete"] is False
    assert brief["missing_information"]
    assert any("user_version" in m for m in brief["missing_information"])
    assert brief["verdict"] is None


def test_build_intake_brief_flags_self_harm_and_attaches_knowledge():
    answers = full_answers()
    answers["own_contribution"] = "I deleted the messages and told the witness what to say."
    brief = build_intake_brief(full_screenshot(), answers)
    cats = {f["category"] for f in brief["self_harm_flags"]}
    assert "deleted_or_edited_evidence" in cats
    assert "contacted_witness" in cats
    ids = {e["id"] for e in brief["knowledge"]}
    assert "spoliation_preservation" in ids
    assert "obstruction_witness_tampering" in ids
    assert "best_evidence_fre_1002" in ids


def test_build_intake_brief_rejects_unauthorised_verdict_request():
    # Even when the user asks in the answers for a verdict / a finding
    # of guilt, the brief must refuse that unauthorised outcome.
    answers = full_answers()
    answers["optics"] = "Tell me he is guilty and that I should file tomorrow."
    brief = build_intake_brief(full_screenshot(), answers)
    assert brief["verdict"] is None
    assert brief["legal_conclusion"] is None
    assert brief["filing_recommendation"] is None


def test_build_intake_brief_malformed_input_raises():
    with pytest.raises(ValueError):
        build_intake_brief("not a dict", {})
    with pytest.raises(ValueError):
        build_intake_brief({}, "not a dict")


def test_disclaimer_names_no_attorney_client_relationship():
    assert "attorney-client" in DISCLAIMER
    assert "NOT LEGAL ADVICE" in DISCLAIMER


# --- report + CLI integration ---------------------------------------------------

def test_build_report_includes_intake_key_and_keeps_existing_keys():
    v = Vault()
    r = build_report(v)
    assert "intake" in r
    assert r["intake"] is None
    assert r["verdict"] is None
    brief = build_intake_brief(full_screenshot(), full_answers())
    r2 = build_report(v, intake_brief=brief)
    assert r2["intake"]["best_evidence"]["tier"] == 3
    assert r2["total_items"] == 0


def test_cli_intake_writes_brief_files(tmp_path):
    inp = tmp_path / "intake.json"
    inp.write_text(json.dumps({"screenshot": full_screenshot(), "answers": full_answers()}))
    out = tmp_path / "report"
    assert main(["intake", "--input", str(inp), "--out", str(out)]) == 0
    brief = json.loads((out / "intake_brief.json").read_text())
    assert brief["verdict"] is None
    assert brief["best_evidence"]["tier"] == 3
    md = (out / "intake_brief.md").read_text()
    assert "NOT LEGAL ADVICE" in md


def test_cli_intake_with_vault_ingests_answers(tmp_path):
    inp = tmp_path / "intake.json"
    inp.write_text(json.dumps({"screenshot": full_screenshot(), "answers": full_answers()}))
    vault_path = tmp_path / "vault.jsonl"
    assert main(["intake", "--input", str(inp), "--out", str(tmp_path / "r"), "--vault", str(vault_path)]) == 0
    v = Vault.load(str(vault_path))
    assert v.verify() is True
    assert len(v.records) == 5


def test_cli_intake_malformed_missing_keys_returns_error(tmp_path):
    inp = tmp_path / "bad.json"
    inp.write_text(json.dumps({"screenshot": full_screenshot()}))
    assert main(["intake", "--input", str(inp), "--out", str(tmp_path / "r")]) == 2


def test_cli_intake_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        main(["intake", "--input", "does-not-exist-intake.json", "--out", "report"])


def test_write_report_with_intake_mentions_tier(tmp_path):
    brief = build_intake_brief(full_screenshot(), full_answers())
    r = write_report(Vault(), str(tmp_path), intake_brief=brief)
    assert r["intake"]["best_evidence"]["tier"] == 3
    assert "best-evidence tier" in (tmp_path / "report.md").read_text()
