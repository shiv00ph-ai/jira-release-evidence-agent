
from src.evaluator import (
    EvidenceCitation,
    RequirementDecision,
    validate_citations,
    reconcile_applicability,
    overall_release_decision
)


# Synthetic test fixtures.
# These tests do not access Jira or invoke an LLM.

MANIFEST = {
    "description": (
        'Target: {"release": "R1.0", '
        '"commit": "abc1234", '
        '"service": "test-service", '
        '"environment": "production", '
        '"prompt": "p2"}'
    )
}

SCOPE = (
    "release R1.0; commit abc1234; "
    "service test-service; environment production."
)

QA_HEADER = (
    "Recorded event 2026-01-01T10:00:00+05:30 "
    "| actor Test Reviewer | role QA Lead\n"
)


def make_evidence(text):

    return {
        "REC-TEST": {
            "source_id": "REC-TEST",
            "jira_key": "TEST-1",
            "kind": "evidence",
            "comments": [
                {
                    "jira_comment_id": "100",
                    "text": QA_HEADER + text,
                    "url": "https://example.com/test/100"
                }
            ]
        }
    }


def make_result(decision, quote, applicability):

    return {
        "requirement_id": "REQ-TEST",
        "decision": decision,
        "explanation": "Synthetic evaluation",
        "next_action": "Review evidence",
        "citations": [
            {
                "source_id": "REC-TEST",
                "jira_comment_id": "100",
                "quote": quote,
                "applicability": applicability,
                "jira_key": "TEST-1",
                "url": "https://example.com/test/100"
            }
        ]
    }


def test_all_pass_returns_ready():

    decisions = [
        {"decision": "PASS"}
        for _ in range(12)
    ]

    assert overall_release_decision(
        decisions
    ) == "READY"


def test_failure_blocks_release():

    decisions = [
        {"decision": "PASS"},
        {"decision": "FAIL"}
    ]

    assert overall_release_decision(
        decisions
    ) == "BLOCKED"


def test_insufficient_requires_review():

    decisions = [
        {"decision": "PASS"},
        {"decision": "INSUFFICIENT_EVIDENCE"}
    ]

    assert overall_release_decision(
        decisions
    ) == "NEEDS_REVIEW"


def test_empty_decisions_require_review():

    assert overall_release_decision(
        []
    ) == "NEEDS_REVIEW"


def test_failure_takes_priority():

    decisions = [
        {"decision": "INSUFFICIENT_EVIDENCE"},
        {"decision": "FAIL"}
    ]

    assert overall_release_decision(
        decisions
    ) == "BLOCKED"


def test_valid_citation():

    text = "All mandatory cases passed."

    evidence = make_evidence(text)

    decision = RequirementDecision(
        requirement_id="REQ-TEST",
        decision="PASS",
        explanation="All cases passed.",
        next_action="None",
        citations=[
            EvidenceCitation(
                source_id="REC-TEST",
                jira_comment_id="100",
                quote=text,
                applicability="applicable"
            )
        ]
    )

    citations, errors = validate_citations(
        decision, evidence
    )

    assert len(citations) == 1
    assert errors == []


def test_fabricated_comment_rejected():

    evidence = make_evidence(
        "All mandatory cases passed."
    )

    decision = RequirementDecision(
        requirement_id="REQ-TEST",
        decision="PASS",
        explanation="Test",
        next_action="None",
        citations=[
            EvidenceCitation(
                source_id="REC-TEST",
                jira_comment_id="999",
                quote="All mandatory cases passed.",
                applicability="applicable"
            )
        ]
    )

    citations, errors = validate_citations(
        decision, evidence
    )

    assert citations == []
    assert len(errors) == 1


def test_fabricated_quote_rejected():

    evidence = make_evidence(
        "10 of 12 cases pass."
    )

    decision = RequirementDecision(
        requirement_id="REQ-TEST",
        decision="PASS",
        explanation="Test",
        next_action="None",
        citations=[
            EvidenceCitation(
                source_id="REC-TEST",
                jira_comment_id="100",
                quote="12 of 12 cases pass.",
                applicability="applicable"
            )
        ]
    )

    citations, errors = validate_citations(
        decision, evidence
    )

    assert citations == []
    assert len(errors) == 1


def test_wrong_prompt_rejected():

    text = (
        f"Evaluation EVAL-100: {SCOPE} "
        "prompt p1. Accuracy 98 percent."
    )

    evidence = make_evidence(text)

    requirement = {
        "description": (
            "Acceptance criterion: Accuracy must "
            "exceed 90 percent using prompt p2."
        )
    }

    result = make_result(
        "PASS", text, "applicable"
    )

    result = reconcile_applicability(
        result,
        evidence,
        MANIFEST,
        requirement
    )

    assert result["decision"] == (
        "INSUFFICIENT_EVIDENCE"
    )


def test_valid_qa_pass_applicability():

    text = (
        f"Test RUN-100: {SCOPE} "
        "20 of 20 mandatory cases pass."
    )

    evidence = make_evidence(text)

    requirement = {
        "description": (
            "Acceptance criterion: All mandatory "
            "cases must pass."
        )
    }

    result = make_result(
        "PASS", text, "context"
    )

    result = reconcile_applicability(
        result,
        evidence,
        MANIFEST,
        requirement
    )

    assert result["citations"][0][
        "applicability"
    ] == "applicable"


def test_valid_qa_failure_applicability():

    text = (
        f"Test RUN-101: {SCOPE} "
        "8 of 10 mandatory cases pass."
    )

    evidence = make_evidence(text)

    requirement = {
        "description": (
            "Acceptance criterion: All mandatory "
            "cases must pass."
        )
    }

    result = make_result(
        "FAIL", text, "context"
    )

    result = reconcile_applicability(
        result,
        evidence,
        MANIFEST,
        requirement
    )

    assert result["citations"][0][
        "applicability"
    ] == "applicable"
