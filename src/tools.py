
import json
from langchain_core.tools import tool

from src.config import (
    DATASET_LABEL,
    JIRA_PROJECT_KEY,
    JIRA_BASE_URL
)

from src.jira_client import JiraClient, from_adf


jira = JiraClient()


def serialize(data):
    return json.dumps(
        data,
        ensure_ascii=False,
        default=str
    )


def extract_label(labels, prefix):

    for label in labels:
        if label.startswith(prefix):
            return label[len(prefix):]

    return ""


def summarize_issue(issue):

    fields = issue["fields"]
    labels = fields.get("labels", [])

    return {
        "jira_key": issue["key"],
        "source_id": extract_label(
            labels, "source-"
        ).upper(),
        "kind": extract_label(labels, "kind-"),
        "release": extract_label(
            labels, "release-"
        ).upper(),
        "summary": fields.get("summary", ""),
        "url": f"{JIRA_BASE_URL}/browse/{issue['key']}"
    }



def resolve_issue(identifier):

    import re

    identifier = identifier.strip().upper()

    # Case 1: Original dataset source ID
    if re.fullmatch(r"(REQ-\d+|REC-\d+|MANIFEST)", identifier):

        source_label = f"source-{identifier.lower()}"

        matches = jira.search_issues(
            extra_jql=f'labels = "{source_label}"'
        )

        matches = [
            issue for issue in matches
            if source_label in issue["fields"].get("labels", [])
        ]

        if not matches:
            raise ValueError(
                f"Source ID not found: {identifier}"
            )

        if len(matches) > 1:
            raise ValueError(
                f"Duplicate source ID: {identifier}"
            )

        jira_key = matches[0]["key"]

    # Case 2: Native Jira ticket key
    elif re.fullmatch(
        rf"{re.escape(JIRA_PROJECT_KEY.upper())}-\d+",
        identifier
    ):

        jira_key = identifier

    else:
        raise ValueError(
            f"Invalid issue identifier: {identifier}"
        )

    # Retrieve the exact Jira issue
    result = jira.get_issue(jira_key)

    fields = result["fields"]
    labels = fields.get("labels", [])

    # Enforce assessment dataset scope
    if DATASET_LABEL not in labels:
        raise ValueError("Issue outside dataset scope")

    # Enforce project scope
    if fields["project"]["key"] != JIRA_PROJECT_KEY:
        raise ValueError("Issue outside project scope")

    # Verify source ID mapping
    if identifier.startswith(("REQ-", "REC-")) or identifier == "MANIFEST":
        if f"source-{identifier.lower()}" not in labels:
            raise ValueError("Source ID mismatch")

    return result


@tool
def search_jira_issues(
    kind: str = "",
    release: str = "",
    keyword: str = "",
    offset: int = 0,
    limit: int = 15
) -> str:
    """Search assessment Jira tickets by kind, release
    and summary keyword. Kind can be requirement,
    manifest, evidence or work. Return a paginated
    list of matching issue identifiers."""

    try:

        issues = jira.search_issues()
        results = []

        for issue in issues:

            item = summarize_issue(issue)

            if kind and item["kind"] != kind.lower():
                continue

            if release and (
                item["release"] != release.upper()
            ):
                continue

            if keyword and (
                keyword.lower() not in
                item["summary"].lower()
            ):
                continue

            results.append(item)

        results.sort(key=lambda item: item["source_id"])

        offset = max(0, offset)
        limit = min(max(1, limit), 20)

        return serialize({
            "total_matches": len(results),
            "offset": offset,
            "results": results[offset:offset + limit],
            "has_more": offset + limit < len(results)
        })

    except Exception as exc:
        return serialize({"error": str(exc)})


@tool
def get_jira_issue(identifier: str) -> str:
    """Retrieve a Jira ticket by Jira key or original
    source ID. Returns description, recorded status,
    release metadata and original source links."""

    try:

        issue = resolve_issue(identifier)
        result = summarize_issue(issue)

        fields = issue["fields"]

        description = fields.get("description")

        result["description"] = (
            from_adf(description)
            if description else ""
        )

        result["jira_status"] = (
            fields.get("status", {}).get("name")
        )

        return serialize(result)

    except Exception as exc:
        return serialize({"error": str(exc)})


@tool
def get_jira_comments(identifier: str) -> str:
    """Retrieve all recorded comments for an in-scope
    Jira issue, preserving original actor names,
    roles, timestamps and Jira comment IDs."""

    try:

        issue = resolve_issue(identifier)
        key = issue["key"]

        comments = jira.get_comments(key)

        result = []

        for comment in comments:

            result.append({
                "jira_comment_id": comment["id"],
                "text": from_adf(comment["body"]),
                "url": (
                    f"{JIRA_BASE_URL}/browse/{key}"
                    f"?focusedCommentId={comment['id']}"
                )
            })

        return serialize({
            "jira_key": key,
            "source_id": summarize_issue(issue)["source_id"],
            "comment_count": len(result),
            "comments": result
        })

    except Exception as exc:
        return serialize({"error": str(exc)})


@tool
def get_linked_issues(identifier: str) -> str:
    """Discover Jira tickets linked to an in-scope
    issue. Follow these relationships to investigate
    verification evidence and downstream dependencies."""

    try:

        issue = resolve_issue(identifier)

        allowed = {
            item["key"]: item
            for item in jira.search_issues()
        }

        results = []

        for link in issue["fields"].get(
            "issuelinks", []
        ):

            linked = (
                link.get("outwardIssue")
                or link.get("inwardIssue")
            )

            if not linked:
                continue

            key = linked["key"]

            if key not in allowed:
                continue

            item = summarize_issue(allowed[key])

            item["relationship"] = (
                link["type"]["name"]
            )

            results.append(item)

        return serialize({
            "jira_key": issue["key"],
            "linked_count": len(results),
            "linked_issues": results
        })

    except Exception as exc:
        return serialize({"error": str(exc)})


TOOLS = [
    search_jira_issues,
    get_jira_issue,
    get_jira_comments,
    get_linked_issues
]


@tool
def inspect_jira_record(identifier: str) -> str:
    """Inspect a Jira record by source ID or Jira key.
    Returns its description, recorded comments, comment
    citations and outgoing source relationships.
    Use this to investigate requirements, verification
    records, approvals and dependencies."""

    try:
        issue = resolve_issue(identifier)
        result = summarize_issue(issue)

        fields = issue["fields"]

        description = from_adf(
            fields["description"]
        )

        result["description"] = description

        source_links = []

        for line in description.splitlines():
            if line.startswith("Source links:"):
                source_links = [
                    item.strip()
                    for item in line.split(":", 1)[1].split(",")
                    if item.strip()
                ]
                break

        result["source_links"] = source_links

        result["comments"] = [
            {
                "jira_comment_id": comment["id"],
                "text": from_adf(comment["body"]),
                "url": (
                    f"{JIRA_BASE_URL}/browse/{issue['key']}"
                    f"?focusedCommentId={comment['id']}"
                )
            }
            for comment in jira.get_comments(issue["key"])
        ]

        result["comment_count"] = len(result["comments"])

        return serialize(result)

    except Exception as exc:
        return serialize({"error": str(exc)})


INVESTIGATION_TOOLS = [
    search_jira_issues,
    inspect_jira_record,
    get_linked_issues
]
