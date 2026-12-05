
import json
from collections import Counter
from datetime import datetime, timezone

from src.config import OUTPUT_DIR


def save_json(filename, data):

    path = OUTPUT_DIR / filename

    path.write_text(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
            default=str
        ),
        encoding="utf-8"
    )

    return path


def generate_reports(
    target,
    decisions,
    investigations,
    overall_decision,
    metrics,
    bootstrap
):

    counts = Counter(
        item["decision"] for item in decisions
    )

    generated_at = datetime.now(
        timezone.utc
    ).isoformat()

    report = {
        "generated_at": generated_at,
        "target": target,
        "overall_decision": overall_decision,
        "summary": {
            "total_requirements": len(decisions),
            "pass": counts["PASS"],
            "fail": counts["FAIL"],
            "insufficient_evidence": counts[
                "INSUFFICIENT_EVIDENCE"
            ]
        },
        "requirements": decisions
    }

    save_json(
        "release_report.json",
        report
    )

    save_json(
        "investigation_trace.json",
        {
            "target": target,
            "bootstrap": bootstrap,
            "investigations": investigations
        }
    )

    save_json(
        "execution_metrics.json",
        metrics
    )

    # Generate human-readable Markdown report.

    lines = [
        "# Jira Release Evidence Assessment",
        "",
        f"Generated: {generated_at}",
        "",
        f"## Overall decision: {overall_decision}",
        "",
        "## Target release",
        "",
        "| Parameter | Value |",
        "|---|---|"
    ]

    for key, value in target.items():
        lines.append(
            f"| {key.capitalize()} | {value} |"
        )

    lines.extend([
        "",
        "## Assessment summary",
        "",
        "| Decision | Count |",
        "|---|---:|",
        f"| PASS | {counts['PASS']} |",
        f"| FAIL | {counts['FAIL']} |",
        (
            "| INSUFFICIENT_EVIDENCE | "
            f"{counts['INSUFFICIENT_EVIDENCE']} |"
        ),
        f"| Total | {len(decisions)} |",
        "",
        "## Requirement overview",
        "",
        "| Requirement | Decision |",
        "|---|---|"
    ])

    for item in decisions:

        lines.append(
            f"| {item['requirement_id']} | "
            f"{item['decision']} |"
        )

    for item in decisions:

        requirement_id = item["requirement_id"]

        lines.extend([
            "",
            f"## {requirement_id} — "
            f"{item.get('summary', '')}",
            "",
            f"**Decision:** {item['decision']}",
            "",
            "**Acceptance criterion:**",
            "",
            item.get(
                "acceptance_criterion",
                "Not retrieved"
            ),
            "",
            "**Explanation:**",
            "",
            item["explanation"],
            "",
            "**Supporting Jira evidence:**",
            ""
        ])

        if item.get("jira_url"):
            lines.append(
                f"Requirement: [{requirement_id}]"
                f"({item['jira_url']})"
            )
            lines.append("")

        if not item.get("citations"):

            lines.append(
                "No validated supporting citations."
            )

        for citation in item.get("citations", []):

            lines.extend([
                (
                    f"- [{citation['jira_key']} / "
                    f"Comment {citation['jira_comment_id']}]"
                    f"({citation['url']})"
                ),
                (
                    f"  - Source: "
                    f"{citation['source_id']}"
                ),
                (
                    f"  - Applicability: "
                    f"{citation['applicability']}"
                ),
                f"  - Evidence: {citation['quote']}"
            ])

        lines.extend([
            "",
            "**Outstanding verification / next action:**",
            "",
            item["next_action"]
        ])

        if item.get("missing_links"):
            lines.append(
                "\nMissing linked records: "
                + ", ".join(item["missing_links"])
            )

        if item.get("missing_dependencies"):
            lines.append(
                "\nMissing dependencies: "
                + ", ".join(
                    item["missing_dependencies"]
                )
            )

        if item.get("errors"):

            lines.extend([
                "",
                "**Investigation or evaluation errors:**"
            ])

            for error in item["errors"]:
                lines.append(f"- {error}")

    lines.extend([
        "",
        "## Execution metrics",
        "",
        f"- Model: {metrics['model']}",
        f"- Provider: {metrics['provider']}",
        (
            "- Total assessment time: "
            f"{metrics['execution_seconds']} seconds"
        ),
        (
            "- Investigation tool calls: "
            f"{metrics['investigation_tool_calls']}"
        ),
        (
            "- Investigation model rounds: "
            f"{metrics['investigation_model_rounds']}"
        ),
        (
            "- Total reported input tokens: "
            f"{metrics['usage']['input_tokens']}"
        ),
        (
            "- Total reported output tokens: "
            f"{metrics['usage']['output_tokens']}"
        ),
        (
            "- Total reported tokens: "
            f"{metrics['usage']['total_tokens']}"
        ),
        "",
        "## Methodology and limitations",
        "",
        "- Evidence was retrieved from scoped Jira records.",
        "- LangGraph orchestrated model-selected tools.",
        "- Requirement evaluation used a local LLM.",
        "- Citation IDs and quotations were validated in Python.",
        "- Release aggregation used deterministic rules.",
        "- Citation validity does not guarantee semantic correctness.",
        "- Missing evidence and execution errors are reported.",
        "- Token usage is based on available provider metadata."
    ])

    report_path = OUTPUT_DIR / "release_report.md"

    report_path.write_text(
        "\n".join(lines),
        encoding="utf-8"
    )

    return report_path
