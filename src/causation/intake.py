from __future__ import annotations
"""Screenshot intake — an agentic interview that builds a lawyer-ready
brief without deciding anything.

A user starts with a screenshot. This module does not do OCR and does
not verify that a transcription is accurate: the text it works with is
the text supplied with the screenshot record, and the original file is
what must be preserved. What it does do, deterministically and in the
open, is:

1. Parse the screenshot record — what was supplied, what is missing
   (crop, metadata, original, source, full context).
2. Run an agentic interview in a fixed order. It asks for the user's
   version, what the user's own actions contributed, the other side's
   version, witnesses, and optics (how it reads to a neutral third
   party). The other side's version and the user's own contribution
   are asked for by design: a record that only holds one side is not
   evidence symmetry, it is advocacy.
3. Check the record against best-evidence principles (general
   information on Fed. R. Evid. 1002, 901 and 106 — see docs/INTAKE.md).
   A screenshot is secondary evidence. The check reports what kind
   of record is present; a court decides admissibility.
4. Flag actions the user reports that may harm their own position
   (deleting or editing material, contacting witnesses, posting
   publicly, admissions in writing, threats, destroying or
   withholding evidence). A flag is a keyword hit to review with a
   lawyer — not proof of harm, and not a finding that harm occurred.
5. Attach the built-in civil / criminal general-knowledge base
   (``KNOWLEDGE_BASE`` / ``knowledge_lookup``). The knowledge lives in
   this module, in plain text, so it can be read, corrected and tested
   — it is general information, never advice about a real case.

Every output carries the disclaimer. ``legal_conclusion``,
``advice`` and ``filing_recommendation`` are always None, and
``verdict`` is always None. This tool does not replace a lawyer.
"""
import re

from .models import EvidenceItem, Kind, Stance

DISCLAIMER = (
    "NOT LEGAL ADVICE. This is general information only. It does not "
    "create an attorney-client relationship, does not assess any real "
    "claim, and does not replace a qualified lawyer in the relevant "
    "jurisdiction. For a real case, consult a lawyer before acting, "
    "deleting anything, contacting anyone, or posting anything."
)

INTERVIEW_DOMAINS = [
    "user_version",
    "own_contribution",
    "other_side_version",
    "witnesses",
    "optics",
]

INTERVIEW_QUESTIONS = {
    "user_version": (
        "What do you think happened, in your own words, in order? "
        "Stick to what you saw, heard, or received — and say what you "
        "do not know."
    ),
    "own_contribution": (
        "What did your own actions contribute? What did you do, say, "
        "send, delete, or post — including anything you now wish you "
        "had not done? This is asked because your own contribution is "
        "part of the record, whether or not it helps you."
    ),
    "other_side_version": (
        "What does the other side say happened, as best you understand "
        "it? What do they think you did? Record their version even "
        "where you disagree with it — do not summarise it as simply "
        "lying."
    ),
    "witnesses": (
        "Who witnessed any of this first-hand, and what did each of "
        "them actually see or hear — as opposed to what they heard "
        "about it afterwards? Name first-hand witnesses separately "
        "from people who only repeated the story."
    ),
    "optics": (
        "How does this read to a neutral third party who knows neither "
        "of you and has only the screenshot and the record so far? "
        "What looks bad, what looks unclear, and what is missing that "
        "such a reader would ask for?"
    ),
}

# General information only. Each entry states what it is about in plain
# terms, names the rule or doctrine it summarises, and records what is
# uncertain or jurisdiction-dependent. Nothing here is advice about a
# real case, and no entry assesses merit in law.
KNOWLEDGE_BASE = [
    {
        "id": "best_evidence_fre_1002",
        "area": "evidence",
        "topic": "Best evidence — original required to prove content",
        "general_information": (
            "Under Fed. R. Evid. 1002, an original writing, recording, "
            "or photograph is generally required to prove its content. "
            "A screenshot is a duplicate / secondary copy. Duplicates "
            "are often admissible (Rule 1003) unless a genuine question "
            "is raised about the original's authenticity or it would be "
            "unfair to admit the duplicate, and other rules (Rule 1004) "
            "cover originals that are lost or destroyed. Whether any of "
            "that applies to a particular screenshot is for a court."
        ),
        "rules_referenced": ["Fed. R. Evid. 1001", "Fed. R. Evid. 1002", "Fed. R. Evid. 1003", "Fed. R. Evid. 1004"],
        "uncertainty": "General federal summary; state rules and the facts of a case vary.",
        "is_legal_advice": False,
    },
    {
        "id": "authentication_fre_901",
        "area": "evidence",
        "topic": "Authentication — showing an item is what it claims to be",
        "general_information": (
            "Under Fed. R. Evid. 901, a proponent must produce evidence "
            "sufficient to support a finding that an item is what the "
            "proponent claims it is. For a screenshot that can mean the "
            "original file, its metadata, testimony from someone with "
            "knowledge, or distinctive characteristics. A cropped image "
            "with no metadata and no source is harder to authenticate "
            "than the original file with its metadata intact."
        ),
        "rules_referenced": ["Fed. R. Evid. 901"],
        "uncertainty": "General federal summary; what suffices is case-specific.",
        "is_legal_advice": False,
    },
    {
        "id": "completeness_fre_106",
        "area": "evidence",
        "topic": "Completeness — an excerpt can mislead without its context",
        "general_information": (
            "Under Fed. R. Evid. 106, when a party introduces part of a "
            "writing or recorded statement, an adverse party may require "
            "introduction of any other part that in fairness ought to be "
            "considered at the same time. A cropped screenshot of one "
            "message, without the messages around it, is the classic "
            "completeness problem: preserve the full thread, not the excerpt."
        ),
        "rules_referenced": ["Fed. R. Evid. 106"],
        "uncertainty": "General federal summary; application is case-specific.",
        "is_legal_advice": False,
    },
    {
        "id": "hearsay_general",
        "area": "evidence",
        "topic": "Hearsay — an out-of-court statement offered for its truth",
        "general_information": (
            "Under Fed. R. Evid. 801-802, hearsay is generally an "
            "out-of-court statement offered to prove the truth of what "
            "it asserts, and is generally inadmissible unless an "
            "exception or exclusion applies. A screenshot of someone's "
            "message is often hearsay when offered for its truth, and "
            "often not hearsay when offered for another purpose (for "
            "example, to show what was said, or its effect on the "
            "listener). Which it is depends on the purpose, and is for "
            "a court or a lawyer to assess."
        ),
        "rules_referenced": ["Fed. R. Evid. 801", "Fed. R. Evid. 802", "Fed. R. Evid. 803", "Fed. R. Evid. 804"],
        "uncertainty": "General federal summary; exceptions are numerous and fact-specific.",
        "is_legal_advice": False,
    },
    {
        "id": "defamation_elements",
        "area": "civil",
        "topic": "Defamation — elements in general terms",
        "general_information": (
            "Defamation in general terms requires a false statement of "
            "fact about the plaintiff, published to a third party, with "
            "the required level of fault, and damages. Public figures "
            "and matters of public concern generally require proof of "
            "actual malice (knowledge of falsity or reckless disregard "
            "for truth). Opinion, true statements, and statements that "
            "no reasonable reader would take as fact are treated "
            "differently. Elements, fault standards and defences vary "
            "by jurisdiction."
        ),
        "rules_referenced": ["State defamation law (varies)", "New York Times v. Sullivan, 376 U.S. 254 (1964)"],
        "uncertainty": "General summary only; elements and defences vary by state.",
        "is_legal_advice": False,
    },
    {
        "id": "civil_conspiracy_agreement",
        "area": "civil",
        "topic": "Civil conspiracy — agreement is the controlling element",
        "general_information": (
            "Civil conspiracy in general terms requires an agreement / "
            "meeting of the minds to achieve an unlawful object. "
            "Parallel behaviour, shared views, and even coordinated "
            "publication do not by themselves show agreement — see "
            "docs/LEGAL.md for Rosenblum v. Budd, 2023 COA 72, and "
            "Coomer v. Donald J. Trump for President, Inc., 2024 COA 35. "
            "Causation's legal layer records coordination tiers "
            "separately from agreement indicia for exactly this reason."
        ),
        "rules_referenced": ["State civil-conspiracy law (varies)", "Rosenblum v. Budd, 2023 COA 72", "Coomer, 2024 COA 35"],
        "uncertainty": "Elements vary by state; the cited cases are Colorado anti-SLAPP decisions.",
        "is_legal_advice": False,
    },
    {
        "id": "spoliation_preservation",
        "area": "civil",
        "topic": "Spoliation — deleting evidence after a duty to preserve arises",
        "general_information": (
            "Once litigation is reasonably anticipated, a party is "
            "generally expected to preserve relevant evidence. "
            "Deleting, altering, or losing it after that point is "
            "called spoliation, and can lead to sanctions or adverse "
            "inferences — whether any sanction follows is a court's "
            "decision, and the duty and its scope vary by jurisdiction "
            "and by the facts. The safe course the tool records is: "
            "preserve the original, do not edit it, and ask a lawyer "
            "before deleting anything."
        ),
        "rules_referenced": ["Fed. R. Civ. P. 37(e)", "State spoliation law (varies)"],
        "uncertainty": "General summary; duty, scope and sanctions vary by jurisdiction.",
        "is_legal_advice": False,
    },
    {
        "id": "obstruction_witness_tampering",
        "area": "criminal",
        "topic": "Obstruction and witness tampering — general information",
        "general_information": (
            "Federal and state law generally prohibit corruptly "
            "obstructing a proceeding and intimidating, threatening, or "
            "corruptly persuading a witness, or telling a witness what "
            "to say. Contacting a witness to coordinate a story, "
            "pressuring them not to speak, or destroying material they "
            "might give are the kinds of conduct these laws address. "
            "Whether any conduct amounts to an offence depends on "
            "intent, the proceeding, and the jurisdiction — this entry "
            "does not assess any person's conduct."
        ),
        "rules_referenced": ["18 U.S.C. 1503", "18 U.S.C. 1512", "State obstruction / tampering law (varies)"],
        "uncertainty": "General summary; elements and penalties vary by jurisdiction.",
        "is_legal_advice": False,
    },
    {
        "id": "harassment_general",
        "area": "criminal",
        "topic": "Harassment — general information",
        "general_information": (
            "Harassment and stalking laws generally address a pattern "
            "of conduct directed at a person that serves no legitimate "
            "purpose and causes fear or substantial emotional distress. "
            "A single angry message, a public post, and a repeated "
            "campaign of calls or messages are treated differently, and "
            "definitions, thresholds and defences vary by state. This "
            "entry does not assess whether any conduct described in an "
            "intake is harassment."
        ),
        "rules_referenced": ["State harassment / stalking law (varies)"],
        "uncertainty": "General summary; definitions and thresholds vary by state.",
        "is_legal_advice": False,
    },
]

# Keyword flags for actions that may harm the user's own position.
# A hit is a flag to review with a lawyer, never proof that harm
# occurred or that any law was broken. Markers are matched against the
# user's own interview answers and the supplied screenshot text.
SELF_HARM_MARKERS = {
    "deleted_or_edited_evidence": [
        "deleted the messages", "deleted the post", "deleted it",
        "edited the screenshot", "altered the screenshot",
        "cropped out", "deleted the screenshot", "wiped the",
        "edited the message",
    ],
    "contacted_witness": [
        "told the witness", "asked the witness to", "messaged the witness",
        "told them what to say", "coached the witness",
        "told the witnesses what to say",
    ],
    "posted_publicly": [
        "posted about it", "posted publicly", "went public",
        "posted the screenshot online", "called them out online",
        "posted it online",
    ],
    "admission_in_writing": [
        "i admitted", "i apologised", "i apologized",
        "i said i did it", "admitted in writing", "i told them i did it",
    ],
    "threat_or_retaliation": [
        "i threatened", "threatened them", "told them i would hurt",
        "get back at them", "i will ruin",
    ],
    "withheld_or_destroyed": [
        "destroyed the", "threw away the", "hid the evidence",
        "withheld evidence", "did not preserve",
    ],
}

_SELF_HARM_NOTES = {
    "deleted_or_edited_evidence": (
        "Deletion or editing after a dispute arises can raise "
        "spoliation / preservation questions. Preserve the original "
        "and do not delete or edit further material; ask a lawyer "
        "before deleting anything."
    ),
    "contacted_witness": (
        "Contacting a witness about what to say can raise witness-"
        "tampering / obstruction questions. Do not contact witnesses "
        "about their account; leave witness contact to a lawyer."
    ),
    "posted_publicly": (
        "Posting publicly can create new evidence, new exposure, and "
        "new claims. Do not post further about the dispute; preserve "
        "what was already posted."
    ),
    "admission_in_writing": (
        "A written admission can be used as evidence. Do not send "
        "further written admissions or apologies about the facts; "
        "discuss wording with a lawyer first."
    ),
    "threat_or_retaliation": (
        "A threat can itself be evidence and can create separate "
        "exposure. Do not send further threats; preserve the record "
        "and discuss it with a lawyer."
    ),
    "withheld_or_destroyed": (
        "Withholding or destroying material can raise spoliation "
        "questions. Preserve what remains and ask a lawyer before "
        "withholding or destroying anything."
    ),
}


def _is_blank(value) -> bool:
    return value is None or str(value).strip() == ""


def _contains_any(haystack: str, markers) -> str | None:
    lowered = haystack.lower()
    for marker in markers:
        if marker in lowered:
            return marker
    return None


def parse_screenshot(record: dict) -> dict:
    """Parse a screenshot record as supplied — no OCR, no verification.

    ``record`` is a dict the caller supplies, for example from a file
    upload form: ``filename``, ``file_hash`` / ``sha256``,
    ``transcribed_text`` (or ``text``), ``source_platform``,
    ``source_url``, ``captured_at``, and booleans ``is_cropped``,
    ``has_metadata``, ``original_available``, ``full_context``.

    The tool does not verify the transcription and does not claim the
    screenshot is authentic. It records what was supplied and what is
    missing, so the best-evidence check and the lawyer's brief can see
    the gaps. A non-dict record is malformed input and raises
    ValueError; an empty dict is a valid record of nothing supplied.
    """
    if not isinstance(record, dict):
        raise ValueError("screenshot record must be a dict")
    text = str(record.get("transcribed_text", "") or record.get("text", "") or "")
    file_hash = str(record.get("file_hash", "") or record.get("sha256", "") or "")
    is_cropped = bool(record.get("is_cropped", False))
    has_metadata = bool(record.get("has_metadata", False))
    original_available = bool(record.get("original_available", False))
    full_context = bool(record.get("full_context", False))
    source_url = str(record.get("source_url", "") or "")
    flags = []
    uncertainty = []
    if _is_blank(text):
        flags.append("no_text_supplied")
        uncertainty.append("No transcribed text was supplied with the screenshot.")
    if _is_blank(file_hash):
        flags.append("no_file_hash")
        uncertainty.append("No file hash supplied — the file cannot be matched to this record later.")
    if is_cropped:
        flags.append("cropped")
        uncertainty.append("Screenshot is cropped — context outside the crop is missing.")
    if not has_metadata:
        flags.append("no_metadata")
        uncertainty.append("No metadata supplied — capture time, device and source are unverified.")
    if not original_available:
        flags.append("no_original_available")
        uncertainty.append("Original file / post not available — only this copy was supplied.")
    if _is_blank(source_url):
        flags.append("no_source_url")
        uncertainty.append("No source URL supplied — the screenshot cannot be traced to its source.")
    if not full_context:
        flags.append("excerpt_only")
        uncertainty.append("Full context not supplied — the screenshot may be an excerpt of a longer thread.")
    return {
        "filename": str(record.get("filename", "") or ""),
        "file_hash": file_hash,
        "text": text,
        "word_count": len(text.split()),
        "char_count": len(text),
        "mentions": sorted(set(re.findall(r"@[\w_]+", text))),
        "urls_in_text": sorted(set(re.findall(r"https?://\S+", text))),
        "source_platform": str(record.get("source_platform", "") or ""),
        "source_url": source_url,
        "captured_at": str(record.get("captured_at", "") or ""),
        "is_cropped": is_cropped,
        "has_metadata": has_metadata,
        "original_available": original_available,
        "full_context": full_context,
        "flags": flags,
        "uncertainty": uncertainty,
        "ocr_note": (
            "Text is the transcription supplied with the record. This tool "
            "does not perform OCR and does not verify transcription accuracy. "
            "Preserve the original screenshot file."
        ),
    }


def next_interview_question(answers: dict) -> dict | None:
    """Return the next unanswered interview domain, in fixed order.

    The order is deliberate: the user's version first, then their own
    contribution, then the other side's version, then witnesses, then
    optics. Returns None when every domain has a non-blank answer.
    A non-dict ``answers`` is malformed input and raises ValueError.
    """
    if not isinstance(answers, dict):
        raise ValueError("answers must be a dict")
    for domain in INTERVIEW_DOMAINS:
        if _is_blank(answers.get(domain)):
            return {"domain": domain, "question": INTERVIEW_QUESTIONS[domain]}
    return None


def interview_completeness(answers: dict) -> dict:
    """How much of the interview is answered, and what is missing.

    Missing domains are listed as missing information, not as proof
    that the other side has no version or that no witnesses exist.
    A non-dict ``answers`` is malformed input and raises ValueError.
    """
    if not isinstance(answers, dict):
        raise ValueError("answers must be a dict")
    answered = [d for d in INTERVIEW_DOMAINS if not _is_blank(answers.get(d))]
    missing = [d for d in INTERVIEW_DOMAINS if _is_blank(answers.get(d))]
    return {
        "answered": answered,
        "missing": missing,
        "answered_count": len(answered),
        "total_domains": len(INTERVIEW_DOMAINS),
        "complete": len(missing) == 0,
        "note": (
            "Missing domains are missing information. An unanswered "
            "'other_side_version' does not mean the other side has no "
            "version; an unanswered 'witnesses' does not mean there "
            "were no witnesses."
        ),
    }


def best_evidence_check(parsed: dict) -> dict:
    """Best-evidence assessment of a parsed screenshot record.

    Tiers describe the *record*, never admissibility:
    - 0: no usable screenshot record (no text and no file hash).
    - 1: screenshot only — no original, cropped, no metadata, or excerpt.
    - 2: screenshot plus an available original, or full context with a source.
    - 3: original available, metadata present, not cropped, full context.
    Even tier 3 is only "best evidence satisfied as far as this tool
    can assess" — a court decides admissibility. ``hearsay_flag`` and
    ``completeness_flag`` are flags to review, not findings.
    A non-dict ``parsed`` is malformed input and raises ValueError.
    """
    if not isinstance(parsed, dict):
        raise ValueError("parsed screenshot must be a dict")
    text = str(parsed.get("text", "") or "")
    has_text = not _is_blank(text)
    has_hash = not _is_blank(parsed.get("file_hash"))
    has_metadata = bool(parsed.get("has_metadata", False))
    is_cropped = bool(parsed.get("is_cropped", False))
    original_available = bool(parsed.get("original_available", False))
    full_context = bool(parsed.get("full_context", False))
    has_source = not _is_blank(parsed.get("source_url"))
    hearsay_flag = any(
        marker in text.lower()
        for marker in ('"said"', "said ", "told me", "they wrote", "he said", "she said")
    ) or ('"' in text)
    completeness_flag = is_cropped or not full_context
    checks = {
        "has_text": has_text,
        "has_file_hash": has_hash,
        "has_metadata": has_metadata,
        "not_cropped": not is_cropped,
        "original_available": original_available,
        "full_context": full_context,
        "has_source_url": has_source,
    }
    if not has_text and not has_hash:
        tier, label = 0, "no usable screenshot record"
        rationale = "No text and no file hash were supplied."
    elif original_available and has_metadata and not is_cropped and full_context:
        tier, label = 3, "original preserved with metadata and full context"
        rationale = (
            "Original available, metadata present, not cropped, full "
            "context supplied — best evidence satisfied as far as this "
            "tool can assess. Admissibility is still for a court."
        )
    elif original_available or (full_context and has_source):
        tier, label = 2, "screenshot plus original or full sourced context"
        rationale = (
            "An original is available, or the full context is supplied "
            "with a source. Preserve the original file."
        )
    else:
        tier, label = 1, "screenshot only — secondary evidence"
        rationale = (
            "Only a copy was supplied, or it is cropped, without "
            "metadata, or an excerpt. A screenshot is secondary "
            "evidence; preserve the original."
        )
    return {
        "tier": tier,
        "tier_label": label,
        "rationale": rationale,
        "checks": checks,
        "hearsay_flag": hearsay_flag,
        "hearsay_note": (
            "Flag to review: the text contains quoted or reported "
            "speech, which may be hearsay if offered for its truth. "
            "Not a finding — purpose matters, and a court decides."
            if hearsay_flag
            else "No quoted or reported speech detected in the supplied text."
        ),
        "completeness_flag": completeness_flag,
        "completeness_note": (
            "Flag to review: cropped or excerpt-only material may "
            "mislead without its context (Fed. R. Evid. 106). "
            "Preserve the full thread."
            if completeness_flag
            else "Full context supplied and not cropped, as far as the record shows."
        ),
        "is_legal_advice": False,
        "legal_conclusion": None,
    }


def self_harm_flags(answers: dict, screenshot_text: str = "") -> list[dict]:
    """Flag reported actions that may harm the user's own position.

    Scans the interview answers and the supplied screenshot text for
    the markers in ``SELF_HARM_MARKERS``. Each hit is a flag to review
    with a lawyer — keyword presence is not proof that harm occurred,
    that any law was broken, or that the conduct was the user's. The
    same flag can fire from the other side's reported conduct; the
    ``source`` field says where the words came from. A non-dict
    ``answers`` is malformed input and raises ValueError.
    """
    if not isinstance(answers, dict):
        raise ValueError("answers must be a dict")
    sources = []
    for domain in INTERVIEW_DOMAINS:
        value = answers.get(domain)
        if not _is_blank(value):
            sources.append((domain, str(value)))
    if not _is_blank(screenshot_text):
        sources.append(("screenshot_text", str(screenshot_text)))
    flags = []
    seen = set()
    for source_name, text in sources:
        for category, markers in SELF_HARM_MARKERS.items():
            marker = _contains_any(text, markers)
            if marker is not None and (category, source_name) not in seen:
                seen.add((category, source_name))
                flags.append({
                    "category": category,
                    "marker": marker,
                    "source": source_name,
                    "note": _SELF_HARM_NOTES[category],
                    "severity": "review_with_lawyer",
                    "is_finding": False,
                })
    return flags


def knowledge_lookup(query: str) -> list[dict]:
    """Search the built-in knowledge base by topic or rule.

    Returns matching entries (copies) for a case-insensitive substring
    match over topic, general information, and rules referenced.
    A blank query returns no entries — the caller should ask for a
    topic, not dump the whole base. Matching is by the entry's own
    text; no entry is advice, and every returned entry carries
    ``is_legal_advice: False``.
    """
    if _is_blank(query):
        return []
    lowered = str(query).lower()
    out = []
    for entry in KNOWLEDGE_BASE:
        haystack = " ".join([
            entry["topic"], entry["general_information"],
            " ".join(entry["rules_referenced"]), entry["area"], entry["id"],
        ]).lower()
        if lowered in haystack:
            out.append(dict(entry))
    return out


def intake_items_from_answers(answers: dict, timestamp: str = "2026-01-01T00:00:00+00:00") -> list[EvidenceItem]:
    """Convert interview answers into vault EvidenceItems.

    The mapping preserves symmetry by construction: the user's version
    is supporting, their own contribution and the other side's version
    are contradicting, witnesses are neutral, and optics is an
    interpretation. Every item is marked self-reported and unverified
    in its uncertainty field — an intake answer is a claim about the
    record, not a verified fact. Blank answers produce no item.
    A non-dict ``answers`` is malformed input and raises ValueError.
    """
    if not isinstance(answers, dict):
        raise ValueError("answers must be a dict")
    mapping = {
        "user_version": ("intake-user-version", Stance.SUPPORTING, Kind.CLAIM,
                         "intake: self-reported user version"),
        "own_contribution": ("intake-own-contribution", Stance.CONTRADICTING, Kind.CLAIM,
                             "intake: self-reported own contribution"),
        "other_side_version": ("intake-other-side-version", Stance.CONTRADICTING, Kind.CLAIM,
                               "intake: other-side version as reported by the user (second-hand, unverified)"),
        "witnesses": ("intake-witnesses", Stance.NEUTRAL, Kind.CLAIM,
                      "intake: witness list as reported by the user (unverified)"),
        "optics": ("intake-optics", Stance.NEUTRAL, Kind.INTERPRETATION,
                   "intake: optics as described by the user"),
    }
    items = []
    for domain in INTERVIEW_DOMAINS:
        value = answers.get(domain)
        if _is_blank(value):
            continue
        item_id, stance, kind, provenance = mapping[domain]
        items.append(EvidenceItem(
            id=item_id, source_id="intake-user", timestamp=timestamp,
            text=str(value), stance=stance, kind=kind, provenance=provenance,
            uncertainty="Self-reported in intake; unverified; preserve originals.",
        ))
    return items


def build_intake_brief(screenshot_record: dict, answers: dict) -> dict:
    """Build the lawyer-ready intake brief from a screenshot + interview.

    The brief preserves both versions, lists what is missing, reports
    the best-evidence tier and any self-harm flags, and attaches the
    relevant general-knowledge entries. It issues no verdict, gives no
    advice, and recommends no filing — those fields are always None.
    Non-dict inputs are malformed and raise ValueError.
    """
    if not isinstance(screenshot_record, dict):
        raise ValueError("screenshot record must be a dict")
    if not isinstance(answers, dict):
        raise ValueError("answers must be a dict")
    parsed = parse_screenshot(screenshot_record)
    completeness = interview_completeness(answers)
    best = best_evidence_check(parsed)
    harms = self_harm_flags(answers, parsed["text"])
    timestamp = parsed["captured_at"] or "2026-01-01T00:00:00+00:00"
    items = intake_items_from_answers(answers, timestamp=timestamp)
    missing = []
    for domain in completeness["missing"]:
        missing.append(f"Interview domain unanswered: {domain} — {INTERVIEW_QUESTIONS[domain]}")
    for flag in parsed["flags"]:
        missing.append(f"Screenshot gap: {flag}")
    if best["tier"] < 3:
        missing.append(f"Best evidence tier {best['tier']} ({best['tier_label']}) — preserve the original.")
    # Relevant knowledge: always best evidence + authentication; add
    # hearsay / completeness / spoliation / tampering entries when the
    # record calls for them. Deduplicated by id, in base order.
    wanted = ["best_evidence_fre_1002", "authentication_fre_901"]
    if best["hearsay_flag"]:
        wanted.append("hearsay_general")
    if best["completeness_flag"]:
        wanted.append("completeness_fre_106")
    harm_categories = {h["category"] for h in harms}
    if "deleted_or_edited_evidence" in harm_categories or "withheld_or_destroyed" in harm_categories:
        wanted.append("spoliation_preservation")
    if "contacted_witness" in harm_categories:
        wanted.append("obstruction_witness_tampering")
    if "threat_or_retaliation" in harm_categories:
        wanted.append("harassment_general")
    knowledge = [dict(e) for e in KNOWLEDGE_BASE if e["id"] in wanted]
    return {
        "disclaimer": DISCLAIMER,
        "not_legal_advice": True,
        "legal_conclusion": None,
        "advice": None,
        "filing_recommendation": None,
        "verdict": None,
        "screenshot": parsed,
        "interview": {
            "completeness": completeness,
            "answers": {d: str(answers.get(d, "") or "") for d in INTERVIEW_DOMAINS},
            "questions": dict(INTERVIEW_QUESTIONS),
        },
        "best_evidence": best,
        "self_harm_flags": harms,
        "knowledge": knowledge,
        "knowledge_note": (
            "General information from the built-in knowledge base. "
            "Use knowledge_lookup() for other topics. None of it is "
            "advice about a real case."
        ),
        "missing_information": missing,
        "vault_items": [it.to_dict() for it in items],
        "lawyer_brief": {
            "user_version": str(answers.get("user_version", "") or ""),
            "own_contribution": str(answers.get("own_contribution", "") or ""),
            "other_side_version": str(answers.get("other_side_version", "") or ""),
            "witnesses_as_reported": str(answers.get("witnesses", "") or ""),
            "optics_as_described": str(answers.get("optics", "") or ""),
            "screenshot_tier": best["tier"],
            "screenshot_tier_label": best["tier_label"],
            "self_harm_flag_count": len(harms),
            "note": (
                "Brief for a lawyer: both versions preserved as reported, "
                "gaps listed above, originals to be supplied separately. "
                "This brief does not assess the case."
            ),
        },
    }
