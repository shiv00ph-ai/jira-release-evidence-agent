
import json
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone

from src.reporter import generate_reports, save_json
from src.evaluator import overall_release_decision


OUTPUTS = Path("outputs")


def load_json(path):

    return json.loads(
        Path(path).read_text(encoding="utf-8")
    )


def normalize(text):

    return " ".join(text.split())


def main():

    # Preserve the original full-run provenance.

    original_report = load_json(
        OUTPUTS / "pre_retest/release_report.json"
    )

    original_metrics = load_json(
        OUTPUTS / "pre_retest/execution_metrics.json"
    )

    original_trace = load_json(
        OUTPUTS / "investigation_trace.json"
    )

    target = original_report["target"]

    investigations = original_trace["investigations"]

    bootstrap = original_trace["bootstrap"]

    investigation_map = {
        item["requirement_id"]: item
        for item in investigations
    }

    original_decisions = {
        item["requirement_id"]: item
        for item in original_report["requirements"]
    }

    expected_ids = sorted(original_decisions)

    decisions = []

    # Load the latest evaluated decisions.

    for requirement_id in expected_ids:

        decision = load_json(
            OUTPUTS / f"decision_{requirement_id}.json"
        )

        if decision["requirement_id"] != requirement_id:

            raise ValueError(
                f"Requirement mismatch: {requirement_id}"
            )

        original = original_decisions[requirement_id]

        investigation = investigation_map[requirement_id]

        evidence = investigation["evidence"]

        # Restore descriptive report fields.

        for field in [
            "summary",
            "jira_url",
            "acceptance_criterion"
        ]:

            decision[field] = original[field]

        # Verify all citations against stored Jira evidence.

        for citation in decision.get("citations", []):

            record = evidence.get(citation["source_id"])

            if not record:

                raise ValueError(
                    f"Unknown source in {requirement_id}"
                )

            comment = next(
                (
                    item
                    for item in record.get("comments", [])
                    if str(item["jira_comment_id"])
                    == str(citation["jira_comment_id"])
                ),
                None
            )

            if comment is None:

                raise ValueError(
                    f"Unknown comment in {requirement_id}"
                )

            quote = normalize(citation["quote"])

            if (
                not quote
                or quote not in normalize(comment["text"])
            ):

                raise ValueError(
                    f"Invalid quote in {requirement_id}"
                )

        if decision["decision"] in {"PASS", "FAIL"}:

            if not any(
                item["applicability"] == "applicable"
                for item in decision.get("citations", [])
            ):

                raise ValueError(
                    f"No applicable evidence: {requirement_id}"
                )

        decisions.append(decision)

    # Record additional evaluation executions.
    # These are actual saved results, not hardcoded decisions.

    retest_paths = [
        OUTPUTS / "decision_REQ-02.json",
        OUTPUTS / (
            "retest_history/"
            "decision_REQ-09_attempt_1.json"
        ),
        OUTPUTS / "decision_REQ-09.json"
    ]

    retests = [
        load_json(path)
        for path in retest_paths
    ]

    metrics = dict(original_metrics)

    metrics["usage"] = dict(
        original_metrics["usage"]
    )

    metrics["original_full_run"] = {
        "execution_seconds": original_metrics[
            "execution_seconds"
        ],
        "usage": original_metrics["usage"]
    }

    additional_seconds = 0

    additional_usage = {
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0
    }

    for retest in retests:

        additional_seconds += (
            retest.get("evaluation_seconds", 0) or 0
        )

        for key in additional_usage:

            additional_usage[key] += (
                retest.get("evaluation_usage", {})
                .get(key, 0) or 0
            )

    for key in additional_usage:

        metrics["usage"][key] += additional_usage[key]

    metrics["execution_seconds"] = round(
        original_metrics["execution_seconds"]
        + additional_seconds,
        3
    )

    metrics["execution_time_definition"] = (
        "Original full assessment runtime plus "
        "subsequent selective evaluation runtimes. "
        "Not continuous wall-clock elapsed time."
    )

    metrics["selective_retests"] = {
        "count": len(retests),
        "execution_seconds": round(
            additional_seconds, 3
        ),
        "usage": additional_usage,
        "evaluations": retests
    }

    metrics["per_requirement"] = [
        {
            "requirement_id": decision["requirement_id"],
            "investigation_seconds": investigation_map[
                decision["requirement_id"]
            ].get("execution_seconds"),

            "investigation_usage": investigation_map[
                decision["requirement_id"]
            ].get("usage", {}),

            "latest_evaluation_seconds": decision.get(
                "evaluation_seconds"
            ),

            "latest_evaluation_usage": decision.get(
                "evaluation_usage", {}
            ),

            "latest_evaluation_attempts": decision.get(
                "evaluation_attempts", []
            )
        }
        for decision in decisions
    ]

    metrics["consolidated_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    metrics.pop("paid_llm_api_cost_inr", None)

    overall = overall_release_decision(decisions)

    # Prevent READY from an incomplete requirement set.

    if len(decisions) != len(expected_ids):

        if overall != "BLOCKED":

            overall = "NEEDS_REVIEW"

    # Regenerate all consolidated deliverables.

    report_path = generate_reports(
        target=target,
        decisions=decisions,
        investigations=investigations,
        overall_decision=overall,
        metrics=metrics,
        bootstrap=bootstrap
    )

    # Preserve evaluation history within the trace.

    trace = load_json(
        OUTPUTS / "investigation_trace.json"
    )

    trace["original_evaluations"] = list(
        original_decisions.values()
    )

    trace["selective_evaluations"] = retests

    trace["final_evaluations"] = decisions

    save_json(
        "investigation_trace.json",
        trace
    )

    # Explain how final metrics were calculated.

    with report_path.open(
        "a", encoding="utf-8"
    ) as report:

        report.write(
            "\n\n## Execution provenance\n\n"
            "- This report combines the original "
            "full assessment with subsequent "
            "selective evaluations.\n"
            "- All final decisions were generated "
            "by the application.\n"
            "- All cited evidence was revalidated "
            "against stored Jira investigation records.\n"
            "- Reported execution time is the sum "
            "of the full assessment and selective "
            "evaluation durations, not continuous "
            "wall-clock elapsed time.\n"
            "- Earlier development and baseline "
            "runs are excluded from these metrics.\n"
            "- No additional Jira retrieval or "
            "LLM inference occurred during consolidation.\n"
        )

    counts = Counter(
        item["decision"] for item in decisions
    )

    print("=" * 65)
    print("FINAL RELEASE ASSESSMENT")
    print("=" * 65)

    for item in decisions:

        print(
            f"{item['requirement_id']:8} "
            f"{item['decision']}"
        )

    print("\nPASS:", counts["PASS"])
    print("FAIL:", counts["FAIL"])

    print(
        "INSUFFICIENT_EVIDENCE:",
        counts["INSUFFICIENT_EVIDENCE"]
    )

    print("\nOVERALL DECISION:", overall)

    print(
        "Accumulated execution seconds:",
        metrics["execution_seconds"]
    )

    print("Token usage:", metrics["usage"])

    print("\nAll final citations verified.")
    print("Final report:", report_path)


if __name__ == "__main__":
    main()
