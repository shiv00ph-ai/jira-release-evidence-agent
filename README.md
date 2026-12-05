
# Jira Release Evidence Agent

An autonomous, tool-using AI agent that evaluates software
release readiness by investigating requirements, QA results,
approvals, defects and dependencies stored in Jira.

The system combines LangGraph-based agentic orchestration,
local LLM inference, structured evidence evaluation and
deterministic validation to produce auditable release decisions.

## 1. Assessment Results

| Parameter | Value |
|---|---|
| Target release | R2.4 |
| Target commit | b7a91f2 |
| Target prompt | p7 |
| Service | atlas-assistant |
| Environment | production |
| Overall decision | BLOCKED |
| Requirements assessed | 12 |
| PASS | 4 |
| FAIL | 4 |
| INSUFFICIENT_EVIDENCE | 4 |

### Requirement Decisions

| ID | Requirement | Decision |
|---|---|---|
| REQ-01 | Automated regression tests | PASS |
| REQ-02 | Customer document isolation | FAIL |
| REQ-03 | Answer quality | INSUFFICIENT_EVIDENCE |
| REQ-04 | Response latency | PASS |
| REQ-05 | Model usage cost | FAIL |
| REQ-06 | Production security approval | INSUFFICIENT_EVIDENCE |
| REQ-07 | Sensitive log redaction | PASS |
| REQ-08 | Human handoff delivery | FAIL |
| REQ-09 | Rollback rehearsal | INSUFFICIENT_EVIDENCE |
| REQ-10 | Document parsing completeness | PASS |
| REQ-11 | Keyboard accessibility | INSUFFICIENT_EVIDENCE |
| REQ-12 | Streaming completion integrity | FAIL |

The release is blocked by confirmed failures in document
isolation, model usage cost, handoff delivery and streaming
completion integrity.

The rollback requirement remains unresolved because two
equally authoritative QA records provide contradictory
results without explicit supersession.

## 2. Technology Stack

- Python 3.14
- LangGraph
- LangChain
- Ollama
- Qwen3 8B
- Jira Cloud REST API v3
- Pydantic
- Requests
- Python-dotenv
- Pytest

## 3. System Architecture

```mermaid
flowchart TD
    A[Assessment Dataset] --> B[Repeatable Importer]
    B --> C[(Jira Cloud)]
    D[CLI Entry Point] --> E[Discover Manifest]
    E --> C
    E --> F[LangGraph Investigation Agent]
    F --> G[Qwen3 Tool Selection]
    G --> H[Jira Retrieval Tools]
    H --> C
    H --> I[Evidence Collection]
    I --> F
    F --> J[Structured LLM Evaluation]
    J --> K[Deterministic Validation]
    K --> L[Requirement Decision]
    L --> M[Release Aggregation]
    M --> N[Report Generator]
    N --> O[Markdown Report]
    N --> P[JSON Report]
    N --> Q[Investigation Trace]
    N --> R[Execution Metrics]
```

The original dataset is used only during ingestion and
import integrity verification. Release assessment evidence
is retrieved from Jira.

## 4. Agentic Investigation Workflow

1. Discover the target release manifest.
2. Identify manifest-linked mandatory requirements.
3. Initialize a separate investigation for each requirement.
4. Allow the LLM to select appropriate Jira retrieval tools.
5. Retrieve relevant records, comments and relationships.
6. Follow relevant downstream evidence dependencies.
7. Stop when the investigation completes or execution
   limits are reached.
8. Evaluate collected evidence against acceptance criteria.
9. Validate citations and evidence applicability.
10. Aggregate requirement decisions and generate reports.

The investigation is not a fixed script that sends the
entire dataset to an LLM. The model selects tools and
arguments dynamically based on retrieved evidence.

## 5. Available Investigation Tools

| Tool | Responsibility |
|---|---|
| search_jira_issues | Search scoped Jira records |
| inspect_jira_record | Retrieve descriptions, metadata and comments |
| get_linked_issues | Discover related Jira records |

Supporting retrieval functions also provide individual
issue and comment access.

All investigation tools operate within the configured
Jira project and dataset label.

## 6. Evidence Evaluation

The evaluator combines structured LLM reasoning with
deterministic Python validation.

The LLM interprets acceptance criteria, identifies relevant
evidence and proposes a structured requirement decision.

Python validation checks:

- Source record existence.
- Jira comment ID existence.
- Exact evidence quotation validity.
- Target release configuration.
- Explicit prompt-version compatibility.
- QA authority for supported validation patterns.
- Applicable numerical test results.
- Cross-customer isolation failures.
- Explicit test-result supersession.
- Supported unresolved contradiction patterns.

Evidence classifications include:

- applicable
- inapplicable
- context

A valid citation establishes that the quoted evidence exists.
It does not independently guarantee correct semantic reasoning.

## 7. Decision Policy

### Requirement Decisions

PASS:
Affirmative applicable evidence establishes acceptance.

FAIL:
Applicable evidence establishes a violation of the
acceptance criterion.

INSUFFICIENT_EVIDENCE:
Evidence is missing, inapplicable, incomplete or
authoritatively contradictory without resolution.

### Overall Release Decision

- BLOCKED: At least one mandatory requirement fails.
- NEEDS_REVIEW: No mandatory failures, but one or more
  requirements have insufficient evidence.
- READY: Every mandatory requirement passes.

Overall release aggregation is deterministic.

## 8. Reliability and Security

The implementation includes:

- Project and dataset-label scoping.
- Bounded investigation rounds.
- Bounded tool calls.
- Context-size limits.
- Jira rate-limit retry handling.
- Tool response caching within investigations.
- Structured Pydantic output validation.
- Exact citation verification.
- Explicit error reporting.
- Automatic evaluation retry for empty or invalid output.

If structured evaluation fails, a second bounded attempt
is made with thinking disabled. Failed attempts remain
visible in the execution history.

### Prompt Injection Protection

Jira content is treated as untrusted evidence rather than
instructions.

The supplied assessment includes a comment attempting to
waive a cost acceptance criterion and force a PASS decision.

The agent ignored that instruction and evaluated the
actual measured cost, correctly returning FAIL.

This demonstrates resistance to the supplied injection
example, not a guarantee against every possible injection.

## 9. Project Structure

```text
jira-release-evidence-agent/
├── main.py
├── consolidate.py
├── requirements.txt
├── README.md
├── .env.example
├── .gitignore
├── inputs/
│   └── dataset.json
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── jira_client.py
│   ├── importer.py
│   ├── tools.py
│   ├── state.py
│   ├── prompts.py
│   ├── agent.py
│   ├── evaluator.py
│   └── reporter.py
├── tests/
│   └── test_evaluator.py
└── outputs/
    ├── release_report.md
    ├── release_report.json
    ├── investigation_trace.json
    ├── execution_metrics.json
    ├── import_validation.txt
    └── test_results.txt
```

Additional output files preserve per-requirement
investigations, decisions and retest history.

## 10. Prerequisites

- Python 3.14 or a compatible Python environment.
- Ollama installed and running.
- Jira Cloud account.
- Dedicated Jira project.
- Jira API token.
- Original supplied assessment dataset.

## 11. Installation

Clone the repository and enter the project directory.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Install Ollama from:

https://ollama.com/

Download the local model:

```bash
ollama pull qwen3:8b
```

Ensure the Ollama service is running.

## 12. Environment Configuration

Copy the example configuration:

```bash
cp .env.example .env
```

Configure the following environment variables:

```env
JIRA_BASE_URL=https://your-site.atlassian.net
JIRA_EMAIL=your-email@example.com
JIRA_API_TOKEN=your-api-token
JIRA_PROJECT_KEY=REL
DATASET_LABEL=tyn-release-assessment-v2
TARGET_RELEASE=R2.4

LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3:8b

LANGSMITH_TRACING=false
LANGCHAIN_TRACING_V2=false
```

The current implementation uses the local Ollama endpoint
and Qwen3 8B model. Review src/config.py when changing
model configuration.

Credentials must never be committed to version control.

## 13. Import Assessment Dataset

Place the original supplied dataset at:

```text
inputs/dataset.json
```

Run the importer:

```bash
python -u -m src.importer
```

The importer preserves:

- Original source identifiers.
- Record descriptions.
- Original scenario actors and roles.
- Recorded event timestamps.
- Comment content.
- Dataset labels.
- Issue relationships.

The importer checks for previously imported records,
comments and relationships before creating new ones.

### Import Integrity Verification

The completed import was verified against the original dataset.

| Entity | Expected | Imported |
|---|---:|---:|
| Issues | 400 | 400 |
| Comments | 2059 | 2059 |
| Relationships | 76 | 76 |

Validation result: PASS.

No import integrity errors were reported.

## 14. Execute Full Assessment

```bash
python -u main.py \
  --project REL \
  --dataset-label tyn-release-assessment-v2 \
  --release R2.4
```

The application retrieves the manifest and evaluates
all linked mandatory requirements.

### Investigate an Individual Requirement

```bash
python -u -m src.agent --requirement REQ-01
```

### Evaluate Retrieved Evidence

```bash
python -u -m src.evaluator --requirement REQ-01
```

Individual evaluation uses the stored Jira investigation
evidence rather than reading the original dataset.

## 15. Testing

Run the automated test suite:

```bash
python -m pytest tests/ -v
```

Executed test results:

- Tests collected: 11
- Tests passed: 11
- Tests failed: 0

Coverage includes:

- Overall release decision aggregation.
- Failure precedence.
- Missing evidence handling.
- Valid citation acceptance.
- Fabricated comment rejection.
- Fabricated quotation rejection.
- Prompt-version mismatch detection.
- QA test-result applicability validation.

The tests use synthetic fixtures without requiring live
Jira access or LLM inference.

Contradictory evidence handling, prompt injection
resistance and evaluation retry behavior were additionally
validated during assessment execution.

## 16. Execution Metrics

The submitted assessment includes one complete assessment
run and three subsequent selective evaluations.

| Execution | Duration (seconds) | Tokens |
|---|---:|---:|
| Full assessment | 1818.331 | 289338 |
| Isolation reevaluation | 40.583 | 4151 |
| Rollback retry evaluation | 407.051 | 13311 |
| Rollback contradiction evaluation | 42.899 | 4488 |
| Total | 2308.864 | 311288 |

Total reported input tokens: 284279

Total reported output tokens: 27009

The execution duration is accumulated processing time,
not continuous wall-clock elapsed time.

Earlier development and baseline runs are excluded.

The consolidation script combines the actual saved
evaluation results and verifies their citations against
stored Jira evidence. It does not invoke the LLM or Jira.

Its retest-history inputs correspond to the submitted
assessment execution and are not required for a fresh
standard assessment run.

## 17. Output Deliverables

- outputs/release_report.md
- outputs/release_report.json
- outputs/investigation_trace.json
- outputs/execution_metrics.json
- outputs/import_validation.txt
- outputs/test_results.txt

The investigation trace contains actual tool selections,
tool arguments, retrieved evidence and execution history.

Final requirement decisions were generated by the
application and were not manually assigned.

## 18. Key Design Decisions

### LangGraph

Provides explicit state management, conditional routing,
bounded execution and separation of reasoning from tools.

### Local Qwen3 8B

Supports local inference, tool calling and structured
evaluation without depending on a hosted model endpoint.

### Separate Investigation and Evaluation

Separates evidence discovery from decision-making,
improving traceability and independent debugging.

### Hybrid Validation

Combines semantic reasoning with deterministic checks
to reduce unsupported decisions and citation hallucinations.

### Jira as the Evidence Source

Maintains a consistent evidence boundary and preserves
traceability back to actual Jira records.

### Conservative Failure Handling

Incomplete investigations, invalid citations and
unresolved model failures are surfaced explicitly rather
than silently converted into successful decisions.

## 19. Limitations and Future Improvements

- Local LLM outputs can vary across executions.
- Semantic evidence interpretation remains partly
  dependent on model reasoning.
- Deterministic text patterns are tailored to the
  supplied evidence format.
- Citation validity does not establish semantic correctness.
- Context and tool-call limits may prevent exhaustive
  investigation of unusually large evidence graphs.
- Sequential execution increases assessment latency.
- Some malformed issue lookups remain visible in traces.
- The unit test suite does not cover every agent,
  dependency, retry or contradiction scenario.

Potential improvements include stronger typed evidence
extraction, generalized contradiction detection, broader
automated test coverage, token-aware context management,
parallel independent investigations and persistent caching.

## 20. AI Assistance Disclosure

ChatGPT was used as an AI-assisted development tool
throughout the implementation.

Its assistance included architecture planning, code
scaffolding, debugging, prompt refinement, validation
logic, testing guidance and documentation drafting.

The implementation was executed locally against Jira
Cloud and Ollama. Actual assessment outputs, import
validation results, test results and execution metrics
were produced through application execution.

The final assessment report includes observed results
and preserves the history of selective reevaluations.
