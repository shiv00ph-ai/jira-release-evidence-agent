
import time
import requests

from src.config import (
    JIRA_BASE_URL,
    JIRA_EMAIL,
    JIRA_API_TOKEN,
    JIRA_PROJECT_KEY,
    DATASET_LABEL,
)


def to_adf(text):
    """Convert plain text into Atlassian Document Format."""
    return {
        "version": 1,
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": line}
                ] if line else []
            }
            for line in text.split("\n")
        ]
    }


def from_adf(document):
    """Extract plain text from our imported ADF paragraphs."""
    return "\n".join(
        "".join(
            node.get("text", "")
            for node in paragraph.get("content", [])
        )
        for paragraph in document.get("content", [])
    )


class JiraClient:

    def __init__(self):
        self.session = requests.Session()

        self.session.auth = (
            JIRA_EMAIL,
            JIRA_API_TOKEN
        )

        self.session.headers.update({
            "Accept": "application/json",
            "Content-Type": "application/json"
        })

        self.base_url = f"{JIRA_BASE_URL}/rest/api/3"

    def request(self, method, endpoint, **kwargs):

        url = f"{self.base_url}/{endpoint.lstrip('/')}"

        for attempt in range(5):

            response = self.session.request(
                method,
                url,
                timeout=60,
                **kwargs
            )

            if response.status_code == 429:
                try:
                    delay = float(
                        response.headers.get("Retry-After", 10)
                    )
                except ValueError:
                    delay = 10

                if attempt == 4:
                    response.raise_for_status()

                print(f"Rate limit reached. Retry after {delay}s")
                time.sleep(max(1, delay))
                continue

            if not response.ok:
                raise RuntimeError(
                    f"Jira API error {response.status_code}: "
                    f"{response.text[:500]}"
                )

            if response.content:
                return response.json()

            return {}

    def search_issues(self, extra_jql=""):

        jql = (
            f'project = "{JIRA_PROJECT_KEY}" '
            f'AND labels = "{DATASET_LABEL}"'
        )

        if extra_jql:
            jql += f" AND ({extra_jql})"

        issues = []
        token = None

        while True:

            payload = {
                "jql": jql,
                "fields": [
                    "summary",
                    "description",
                    "labels",
                    "issuelinks",
                    "status"
                ],
                "maxResults": 100
            }

            if token:
                payload["nextPageToken"] = token

            result = self.request(
                "POST",
                "search/jql",
                json=payload
            )

            issues.extend(result.get("issues", []))

            token = result.get("nextPageToken")

            if not token:
                return issues

    def get_issue(self, key):
        return self.request("GET", f"issue/{key}")

    def get_comments(self, key):

        comments = []
        start = 0

        while True:

            result = self.request(
                "GET",
                f"issue/{key}/comment",
                params={
                    "startAt": start,
                    "maxResults": 100
                }
            )

            page = result.get("comments", [])
            comments.extend(page)
            start += len(page)

            if not page or start >= result["total"]:
                return comments

    def create_issue(self, fields):
        return self.request(
            "POST",
            "issue",
            json={"fields": fields}
        )

    def add_comment(self, key, text):
        return self.request(
            "POST",
            f"issue/{key}/comment",
            json={"body": to_adf(text)}
        )

    def link_issues(self, source, target):
        return self.request(
            "POST",
            "issueLink",
            json={
                "type": {"name": "Relates"},
                "outwardIssue": {"key": source},
                "inwardIssue": {"key": target}
            }
        )
