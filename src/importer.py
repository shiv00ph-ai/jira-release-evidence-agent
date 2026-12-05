
import argparse
import json
import time

from src.config import (
    DATASET_PATH,
    DATASET_LABEL,
    JIRA_PROJECT_KEY
)

from src.jira_client import JiraClient, to_adf, from_adf


def import_dataset(limit=None):

    started = time.perf_counter()

    with open(DATASET_PATH, encoding="utf-8") as file:
        dataset = json.load(file)

    if dataset["dataset_label"] != DATASET_LABEL:
        raise ValueError("Dataset label mismatch")

    all_records = dataset["records"]

    source_ids = {
        record["source_id"] for record in all_records
    }

    if len(source_ids) != len(all_records):
        raise ValueError("Duplicate source IDs in dataset")

    for record in all_records:
        for target in record["links"]:
            if target not in source_ids:
                raise ValueError(f"Unknown linked record: {target}")

    records = all_records[:limit] if limit else all_records

    jira = JiraClient()

    source_to_jira = {}

    created = 0
    comments_added = 0
    links_created = 0

    print(f"Dataset: {DATASET_LABEL}")
    print(f"Selected records: {len(records)}")

    # STEP 1: Discover previously imported issues

    print("\nChecking existing Jira issues...")

    existing = jira.search_issues()

    for issue in existing:

        for label in issue["fields"]["labels"]:

            if label.startswith("source-"):

                source_id = label[7:].upper()

                if source_id in source_to_jira:
                    raise ValueError(
                        f"Duplicate Jira source ID: {source_id}"
                    )

                source_to_jira[source_id] = issue["key"]

    # STEP 2: Create Jira issues

    print("\nCreating Jira issues...")

    for index, record in enumerate(records, 1):

        source_id = record["source_id"]

        if source_id in source_to_jira:
            continue

        description = (
            f"Source ID: {source_id}\n"
            f"Record kind: {record['kind']}\n"
            f"Release: {record['release']}\n"
            f"Recorded status: {record['recorded_status']}\n"
            f"Source links: {', '.join(record['links'])}\n\n"
            f"{record['description']}"
        )

        fields = {
            "project": {"key": JIRA_PROJECT_KEY},
            "issuetype": {"name": "Task"},
            "summary": f"[{source_id}] {record['summary']}",
            "description": to_adf(description),
            "labels": [
                DATASET_LABEL,
                f"source-{source_id.lower()}",
                f"kind-{record['kind']}",
                f"release-{record['release'].lower()}"
            ]
        }

        issue = jira.create_issue(fields)

        source_to_jira[source_id] = issue["key"]

        created += 1

        print(
            f"[{index}/{len(records)}] "
            f"{source_id} -> {issue['key']}"
        )

    # STEP 3: Import comments

    print("\nImporting comments...")

    for index, record in enumerate(records, 1):

        source_id = record["source_id"]
        jira_key = source_to_jira[source_id]

        existing_comments = {
            from_adf(comment["body"])
            for comment in jira.get_comments(jira_key)
        }

        for number, comment in enumerate(
            record["comments"], 1
        ):

            text = (
                f"Source comment: {source_id}#{number}\n"
                f"{comment}"
            )

            if text in existing_comments:
                continue

            jira.add_comment(jira_key, text)

            comments_added += 1

        print(
            f"[{index}/{len(records)}] "
            f"Comments imported: {jira_key}"
        )

    # STEP 4: Create Jira issue relationships

    print("\nCreating issue relationships...")

    existing_pairs = set()

    for record in records:

        source_key = source_to_jira[record["source_id"]]

        issue = jira.get_issue(source_key)

        for link in issue["fields"].get("issuelinks", []):

            if link["type"]["name"] != "Relates":
                continue

            linked = (
                link.get("inwardIssue")
                or link.get("outwardIssue")
            )

            if linked:
                existing_pairs.add(
                    frozenset([source_key, linked["key"]])
                )

        for target_id in record["links"]:

            if target_id not in source_to_jira:
                if limit:
                    continue

                raise ValueError(
                    f"Missing linked issue: {target_id}"
                )

            target_key = source_to_jira[target_id]

            if source_key == target_key:
                continue

            pair = frozenset([source_key, target_key])

            if pair in existing_pairs:
                continue

            jira.link_issues(source_key, target_key)

            existing_pairs.add(pair)

            links_created += 1

            print(f"Linked: {source_key} <-> {target_key}")

    # STEP 5: Report import activity

    elapsed = time.perf_counter() - started

    print("\n" + "=" * 45)
    print("IMPORT COMPLETED")
    print("=" * 45)
    print(f"Selected records: {len(records)}")
    print(f"New issues: {created}")
    print(f"New comments: {comments_added}")
    print(f"New relationships: {links_created}")
    print(f"Execution time: {elapsed:.2f} seconds")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--limit",
        type=int,
        default=None
    )

    args = parser.parse_args()

    import_dataset(limit=args.limit)
