
import argparse
import json
import os
import time
from collections import Counter


def main():

    parser = argparse.ArgumentParser(
        description="Jira Release Evidence Agent"
    )

    parser.add_argument("--project")
    parser.add_argument("--dataset-label")
    parser.add_argument("--release")

    args = parser.parse_args()

    # CLI values override environment configuration.

    if args.project:
        os.environ["JIRA_PROJECT_KEY"] = args.project

    if args.dataset_label:
        os.environ["DATASET_LABEL"] = args.dataset_label

    if args.release:
        os.environ["TARGET_RELEASE"] = args.release

    # Import modules after configuring runtime inputs.

    from src.config import (
        JIRA_PROJECT_KEY,
        DATASET_LABEL,
        TARGET_RELEASE,
        OLLAMA_MODEL
    )

    from src.tools import (
        inspect_jira_record,
        search_jira_issues
    )

    from src.agent import investigate

    from src.evaluator import (
        evaluate_requirement,
        overall_release_decision
    )

    from src.reporter import (
        generate_reports,
        save_json
    )

    started = time.perf_counter()

    bootstrap = []
    investigations = []
    decisions = []

    print("=" * 65)
    print("JIRA RELEASE EVIDENCE AGENT")
    print("=" * 65)

    print("Project:", JIRA_PROJECT_KEY)
    print("Dataset:", DATASET_LABEL)
    print("Release:", TARGET_RELEASE)
    print("Model:", OLLAMA_MODEL)
    print("Provider: Local Ollama")

    def bootstrap_tool(tool, arguments):

        tool_started = time.perf_counter()

        try:
            result = json.loads(
                tool.invoke(arguments)
            )
        except Exception as exc:
            result = {"error": str(exc)}

        bootstrap.append({
            "type": "bootstrap_tool_call",
            "tool": tool.name,
            "arguments": arguments,
            "result": result,
            "duration_seconds": round(
                time.perf_counter() - tool_started, 3
            )
        })

        if "error" in result:
            raise RuntimeError(result["error"])

        return result

    # PHASE 1: Discover manifest and requirements.

    try:

        print("\nDiscovering release manifest...")

        manifest_search = bootstrap_tool(
            search_jira_issues,
            {
                "kind": "manifest",
                "release": TARGET_RELEASE
            }
        )

        if manifest_search["total_matches"] != 1:

            raise RuntimeError(
                "Expected exactly one target release manifest"
            )

        manifest_id = manifest_search[
            "results"
        ][0]["source_id"]

        manifest = bootstrap_tool(
            inspect_jira_record,
            {"identifier": manifest_id}
        )

        target_line = next(
            line for line in manifest[
                "description"
            ].splitlines()
            if line.startswith("Target:")
        )

        target = json.loads(
            target_line.split(":", 1)[1].strip()
        )

        if target["release"] != TARGET_RELEASE:

            raise ValueError(
                "Manifest target release mismatch"
            )

        expected_ids = sorted(set(
            manifest.get("source_links", [])
        ))

        if not expected_ids:
            raise RuntimeError(
                "Manifest contains no linked requirements"
            )

        requirement_records = []
        offset = 0

        while True:

            page = bootstrap_tool(
                search_jira_issues,
                {
                    "kind": "requirement",
                    "release": TARGET_RELEASE,
                    "offset": offset,
                    "limit": 20
                }
            )

            requirement_records.extend(
                page["results"]
            )

            if not page["has_more"]:
                break

            if not page["results"]:
                raise RuntimeError(
                    "Unexpected empty search page"
                )

            offset += len(page["results"])

        discovered = {
            record["source_id"]: record
            for record in requirement_records
        }

        missing = set(expected_ids) - set(discovered)

        if missing:

            raise RuntimeError(
                "Manifest requirements missing from Jira: "
                + ", ".join(sorted(missing))
            )

        print("Target:", target)

        print(
            "Manifest requirements:",
            len(expected_ids)
        )

    except Exception as exc:

        save_json(
            "bootstrap_failure.json",
            {
                "error": str(exc),
                "trace": bootstrap
            }
        )

        raise RuntimeError(
            f"Assessment initialization failed: {exc}"
        ) from exc

    # PHASE 2: Investigate and evaluate requirements.

    for index, requirement_id in enumerate(
        expected_ids, 1
    ):

        print("\n" + "=" * 65)

        print(
            f"REQUIREMENT {index}/{len(expected_ids)}: "
            f"{requirement_id}"
        )

        print("=" * 65)

        try:

            investigation = investigate(
                requirement_id,
                manifest
            )

        except Exception as exc:

            investigation = {
                "requirement_id": requirement_id,
                "evidence": {},
                "trace": [],
                "errors": [
                    f"Investigation failed: {exc}"
                ],
                "rounds": 0,
                "tool_calls": 0,
                "usage": {},
                "stop_reason": "runtime_error",
                "execution_seconds": None
            }

        investigations.append(investigation)

        save_json(
            f"investigation_{requirement_id}.json",
            {
                **investigation,
                "manifest_bootstrap": {
                    "result": manifest
                }
            }
        )

        try:

            decision = evaluate_requirement(
                investigation,
                manifest
            )

        except Exception as exc:

            decision = {
                "requirement_id": requirement_id,
                "decision": "INSUFFICIENT_EVIDENCE",
                "explanation": (
                    "Evaluation could not complete."
                ),
                "citations": [],
                "next_action": (
                    "Resolve execution error and reassess."
                ),
                "errors": [
                    f"Evaluation failed: {exc}"
                ],
                "evaluation_usage": {},
                "evaluation_seconds": None
            }

        requirement = investigation.get(
            "evidence", {}
        ).get(requirement_id, {})

        description = requirement.get(
            "description", ""
        )

        criterion = next(
            (
                line.split(":", 1)[1].strip()
                for line in description.splitlines()
                if line.startswith(
                    "Acceptance criterion:"
                )
            ),
            "Not retrieved"
        )

        decision["summary"] = discovered[
            requirement_id
        ]["summary"]

        decision["jira_url"] = discovered[
            requirement_id
        ]["url"]

        decision["acceptance_criterion"] = criterion

        decisions.append(decision)

        save_json(
            f"decision_{requirement_id}.json",
            decision
        )

        print("\nFINAL REQUIREMENT DECISION:")

        print(
            requirement_id,
            "->",
            decision["decision"]
        )

        print(decision["explanation"])

    # PHASE 3: Deterministic release aggregation.

    evaluated_ids = {
        item["requirement_id"]
        for item in decisions
    }

    overall = overall_release_decision(decisions)

    if (
        evaluated_ids != set(expected_ids)
        or len(decisions) != len(expected_ids)
    ):

        if overall != "BLOCKED":
            overall = "NEEDS_REVIEW"

    # PHASE 4: Actual execution metrics.

    usage = {
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0
    }

    for investigation in investigations:

        for key in usage:

            usage[key] += (
                investigation.get("usage", {})
                .get(key, 0) or 0
            )

    for decision in decisions:

        for key in usage:

            usage[key] += (
                decision.get("evaluation_usage", {})
                .get(key, 0) or 0
            )

    metrics = {
        "provider": "Local Ollama",
        "model": OLLAMA_MODEL,

        "execution_seconds": round(
            time.perf_counter() - started, 3
        ),

        "requirements_evaluated": len(decisions),

        "bootstrap_tool_calls": len(bootstrap),

        "investigation_tool_calls": sum(
            item.get("tool_calls", 0)
            for item in investigations
        ),

        "investigation_model_rounds": sum(
            item.get("rounds", 0)
            for item in investigations
        ),

        "usage": usage,


        "per_requirement": [
            {
                "requirement_id": investigation[
                    "requirement_id"
                ],
                "investigation_seconds": investigation[
                    "execution_seconds"
                ],
                "investigation_usage": investigation[
                    "usage"
                ],
                "evaluation_seconds": decision.get(
                    "evaluation_seconds"
                ),
                "evaluation_usage": decision.get(
                    "evaluation_usage", {}
                )
            }
            for investigation, decision in zip(
                investigations, decisions
            )
        ]
    }

    # PHASE 5: Generate submission deliverables.

    path = generate_reports(
        target=target,
        decisions=decisions,
        investigations=investigations,
        overall_decision=overall,
        metrics=metrics,
        bootstrap=bootstrap
    )

    counts = Counter(
        item["decision"]
        for item in decisions
    )

    print("\n" + "=" * 65)
    print("RELEASE ASSESSMENT COMPLETED")
    print("=" * 65)

    for item in decisions:

        print(
            item["requirement_id"],
            "->",
            item["decision"]
        )

    print("\nPASS:", counts["PASS"])
    print("FAIL:", counts["FAIL"])

    print(
        "INSUFFICIENT_EVIDENCE:",
        counts["INSUFFICIENT_EVIDENCE"]
    )

    print("\nOVERALL RELEASE DECISION:", overall)

    print(
        "Execution time:",
        metrics["execution_seconds"],
        "seconds"
    )

    print("Token usage:", usage)
    print("Final report:", path)


if __name__ == "__main__":
    main()
