
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]

load_dotenv(ROOT_DIR / ".env")


def required(name):
    value = os.getenv(name)

    if not value:
        raise ValueError(f"Missing configuration: {name}")

    return value


JIRA_BASE_URL = required("JIRA_BASE_URL").rstrip("/")
JIRA_EMAIL = required("JIRA_EMAIL")
JIRA_API_TOKEN = required("JIRA_API_TOKEN")
JIRA_PROJECT_KEY = required("JIRA_PROJECT_KEY")

DATASET_LABEL = required("DATASET_LABEL")

OLLAMA_BASE_URL = "http://127.0.0.1:11434"
OLLAMA_MODEL = "qwen3:8b"

TARGET_RELEASE = required("TARGET_RELEASE")

DATASET_PATH = ROOT_DIR / "inputs" / "dataset.json"
OUTPUT_DIR = ROOT_DIR / "outputs"

OUTPUT_DIR.mkdir(exist_ok=True)
