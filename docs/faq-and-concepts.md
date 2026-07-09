# Code Review Auditor — FAQ & Concepts

Answers to common questions about models, tools, state, LLM calls, and decorators used in this repository.

---

## Table of contents

1. [What is `Field` in Pydantic?](#1-what-is-field-in-pydantic)
2. [What is `Literal` and what does `=` mean on a field?](#2-what-is-literal-and-what-does--mean-on-a-field)
3. [What does `exit_code: int | None = None` mean?](#3-what-does-exit_code-int--none--none-mean)
4. [Difference between `Finding` and `AggregatedFinding`](#4-difference-between-finding-and-aggregatedfinding)
5. [What is `GitHistorySignal`?](#5-what-is-githistorysignal)
6. [How is finding `id` used across the codebase?](#6-how-is-finding-id-used-across-the-codebase)
7. [Difference between `FindingExplanation` and `WriterOutput`](#7-difference-between-findingexplanation-and-writeroutput)
8. [Where constants live](#8-where-constants-live)
9. [Why pass `OrchestratorOutput` to `with_structured_output`?](#9-why-pass-orchestratoroutput-to-with_structured_output)
10. [What does `llm_utils.py` lines 26–27 do?](#10-what-does-llm_utilspy-lines-2627-do)
11. [How `logging_utils.py` works](#11-how-logging_utilspy-works)
12. [Why is `state.py` not under `models/`?](#12-why-is-statepy-not-under-models)
13. [Why some tools have `@tool` and some do not](#13-why-some-tools-have-tool-and-some-do-not)
14. [Each tool explained with examples](#14-each-tool-explained-with-examples)
15. [What is `@tool`? (not `@command`)](#15-what-is-tool-not-command)

---

## 1. What is `Field` in Pydantic?

In `findings.py`:

```python
findings: list[Finding] = Field(default_factory=list)
```

`Field` comes from **Pydantic** (`from pydantic import BaseModel, Field`). It configures how a model attribute behaves beyond a plain type annotation.

| Piece | Meaning |
|-------|---------|
| `findings: list[Finding]` | This attribute holds a list of `Finding` objects |
| `Field(default_factory=list)` | If you create a `ToolRunResult` **without** passing `findings`, Pydantic calls `list()` to get a **new empty list** |

**Why `default_factory=list` instead of `= []`?**

```python
# BAD — one shared list for every instance (classic Python mutable-default bug)
findings: list[Finding] = []

# GOOD — each instance gets its own fresh list
findings: list[Finding] = Field(default_factory=list)
```

**Example:**

```python
from auditor.models.findings import ToolRunResult

a = ToolRunResult(ok=True)
b = ToolRunResult(ok=False)

a.findings.append({"file": "app.py", ...})  # hypothetical
# b.findings stays [] — they don't share the same list
```

---

## 2. What is `Literal` and what does `=` mean on a field?

```python
severity: Literal["error", "warning", "info"] = "warning"
```

### `Literal[...]` (from Python's `typing` module)

Means: this field may **only** be one of those exact string values — not any arbitrary string.

```python
Finding(severity="error")     # OK
Finding(severity="critical")  # Pydantic ValidationError — not allowed
```

### `= "warning"`

This is a **default value**. If you construct a `Finding` without specifying `severity`, it becomes `"warning"`.

```python
Finding(file="a.py", line=1, column=1, message="x", source_tool="ruff")
# severity is automatically "warning"
```

**Summary:** `Literal` = allowed values; `=` = default when omitted.

---

## 3. What does `exit_code: int | None = None` mean?

```python
exit_code: int | None = None
```

| Part | Meaning |
|------|---------|
| `int \| None` | Type hint: either an integer **or** `None` (Python 3.10+ union syntax) |
| `= None` | Default: if not set, `exit_code` is `None` |

**Why it exists on `ToolRunResult`:**

When `ruff` / `eslint` / `semgrep` run, they return a process exit code. We store it for debugging. If the tool never ran (e.g. `ruff not installed`), there is no exit code → `None`.

**Example:**

```python
# ruff found issues → exit code 1 (still success for us)
ToolRunResult(ok=True, exit_code=1, findings=[...])

# ruff not installed → no subprocess exit code
ToolRunResult(ok=False, skipped_reason="ruff not installed", exit_code=None)
```

---

## 4. Difference between `Finding` and `AggregatedFinding`

| | `Finding` | `AggregatedFinding` |
|---|-----------|---------------------|
| **When created** | By one tool (ruff, eslint, semgrep) | By `aggregator_node` after merging |
| **Scope** | One tool, one raw hit | One `(file, line)` location, possibly multiple tools |
| **`source_tool`** | Single: `"ruff"` | N/A — uses `source_tools: list[str]` |
| **`id`** | No id field | Stable id: `"app.py:3:F401-sec-rule"` |
| **`confidence`** | No | Yes (0.0–1.0, boosted by git history) |
| **`category`** | No | `"style"` / `"security"` / `"other"` |
| **`raw`** | One `raw` dict | `raw_by_tool: dict` per source |

**Example — before aggregation (two `Finding` objects):**

```python
Finding(file="app.py", line=3, rule_id="F401", source_tool="ruff", message="unused import")
Finding(file="app.py", line=3, rule_id="sec-rule", source_tool="semgrep", message="dangerous call", severity="error")
```

**After aggregation (one `AggregatedFinding`):**

```python
AggregatedFinding(
    id="app.py:3:F401-sec-rule",
    file="app.py",
    line=3,
    severity="error",           # highest of merged findings
    message="unused import | dangerous call",
    source_tools=["ruff", "semgrep"],
    confidence=1.0,
    category="security",
    raw_by_tool={"ruff": {...}, "semgrep": {...}},
)
```

`Finding` = raw tool output. `AggregatedFinding` = deduped, scored, report-ready issue.

---

## 5. What is `GitHistorySignal`?

Defined in `models/history.py`. It is **not a lint/security finding** — it has no `line`, `severity`, or `rule_id` of its own.

It captures **risk context from git history** for a file:

```python
GitHistorySignal(
    file="app.py",
    line_ranges=[[12, 14]],       # which added-line ranges were checked
    touch_count=6,                # how many commits touched those lines
    fix_commit_count=2,           # how many had "fix"/"bug"/"hotfix" in subject
    risk_note="recurring fix history",  # or "frequently modified" or ""
    raw_commit_subjects=["fix: null user", "refactor auth", ...],
)
```

**How it's used:** The aggregator looks up `signals_by_file["app.py"]` and **boosts confidence** on findings in that file — it does not create new report rows by itself.

```
git_history_tool  →  git_history_signals  →  aggregator (confidence boost)  →  AggregatedFinding
```

---

## 6. How is finding `id` used across the codebase?

Only **`AggregatedFinding`** has an `id`. Raw `Finding` objects do not.

### Where `id` is created

```python
# aggregator_node.py
id=f"{file}:{line}:{'-'.join(rule_ids)}"
# e.g. "app.py:3:F401-sec-rule"
```

### Where `id` is referenced

| Location | Usage |
|----------|--------|
| `FixSuggestion.finding_id` | Links a fix suggestion back to one aggregated finding |
| `fix_suggestion_agent.py` | `FixSuggestion(finding_id=finding.id, ...)` |
| `FindingExplanation.finding_id` | Links writer prose to one finding |
| `writer_node.py` | Builds `explanations_by_id[f.id]`, contract enforcement if LLM omits an id |
| `llm_fix_tool.py` | Sets `finding_id=finding.id` on the returned `FixSuggestion` |

**Flow:**

```
AggregatedFinding.id = "app.py:3:F401"
        │
        ├─→ FixSuggestion(finding_id="app.py:3:F401", diff_text="...")
        │
        └─→ FindingExplanation(finding_id="app.py:3:F401", explanation="...")
                    │
                    └─→ writer_node joins them into one markdown section
```

The `id` is the **join key** between aggregation → fixes → narrative report. It is never used to decide *whether* a finding exists (that comes from tools only).

---

## 7. Difference between `FindingExplanation` and `WriterOutput`

Both are in `models/report.py` and are produced by the **writer** LLM call.

### `FindingExplanation` — one row of narrative

```python
FindingExplanation(
    finding_id="app.py:3:F401",
    explanation="This unused import adds noise and may hide real issues.",
)
```

- Tied to **one** `AggregatedFinding.id`
- Purely human-readable text
- Never changes severity, confidence, or whether the finding exists

### `WriterOutput` — the full writer response

```python
WriterOutput(
    summary="3 findings across 2 files. Worst severity: error.",
    explanations=[
        FindingExplanation(finding_id="app.py:3:F401", explanation="..."),
        FindingExplanation(finding_id="app.py:10:E501", explanation="..."),
    ],
)
```

- **Container** for the LLM's structured writer response
- `summary` = one paragraph at the top of the report
- `explanations` = list of per-finding narratives

**Division of labor in `writer_node`:**

| Built by | What |
|----------|------|
| LLM (`WriterOutput`) | Summary paragraph + explanations |
| Python (deterministic) | Markdown tables, severity ordering, fix diff blocks, report structure |

---

## 8. Where constants live

Shared domain constants are centralized in:

```
src/auditor/constants.py
```

Includes: `CODE_LANGUAGES`, `ALL_SUB_AGENTS`, `SEVERITY_RANK`, `TOOL_BASE_CONFIDENCE`, `FINDINGS_KEY`, `SYNTHESIZER_STATE_KEYS`, file extensions, diff maps, semgrep severity map, git-history regex, etc.

**Intentionally not moved:**

- `logging_utils.py` internals (`_JSONL_PATH`, formatters) — logging infrastructure, not domain logic
- `WORKER_TOOLS` registry in `worker_tools.py` — wiring/imports, not scalar constants
- `_TIMEOUTS` lambdas in `run_batch_node.py` — read from `settings` at runtime

---

## 9. Why pass `OrchestratorOutput` to `with_structured_output`?

```python
structured_llm = get_llm(temperature=0.0).with_structured_output(OrchestratorOutput)
output: OrchestratorOutput = invoke_structured_with_retry(structured_llm, [...])
```

You are **not** sending an empty object as input. You are telling LangChain/Gemini:

> "Parse your response into **this schema**."

`OrchestratorOutput` is a **Pydantic model class** — a blueprint:

```python
class OrchestratorOutput(BaseModel):
    done: bool = True
    tasks: list[TaskSpec] = Field(default_factory=list)
    execution: Literal["parallel", "sequential"] = "parallel"
    notes: list[str] = Field(default_factory=list)
```

**What actually goes to the LLM:**

```python
[
    SystemMessage(content=prompt_with_changed_files_json),  # instructions + diff data
    HumanMessage(content="Decide the batch of sub-agent tasks for this diff."),
]
```

**What comes back:** Gemini fills in `tasks`, `execution`, `done`, `notes` — validated as `OrchestratorOutput`.

Think of it as a **JSON schema contract**, not user input:

```
LLM prompt (text)  →  Gemini  →  JSON matching OrchestratorOutput  →  Python object
```

Same pattern in `writer_node` (`WriterOutput`) and `llm_fix_tool` (`_LlmFixOutput`).

---

## 10. What does `llm_utils.py` lines 26–27 do?

```python
for attempt in range(1, attempts + 1):
    try:
        return structured_llm.invoke(messages)
    except Exception as e:
        last_exception = e   # ← line 27: remember what went wrong
        if attempt < attempts:
            logger.warning("... retrying ...")
            time.sleep(backoff_seconds)
        else:
            logger.error("... failed after N attempts ...")

raise last_exception   # re-raise after all attempts exhausted
```

**Line 27** saves the caught exception in `last_exception` so that after the loop finishes (all retries failed), line 39 can `raise last_exception` and propagate the real error to the caller.

**Example timeline** (`retries=1` → 2 total attempts):

```
Attempt 1: Gemini returns malformed JSON → Exception caught → last_exception = that error → sleep 1s
Attempt 2: Still fails → last_exception updated → log error → loop ends
raise last_exception  → orchestrator_node's except block runs → _rule_based_batch(diff)
```

The orchestrator (and writer) **catch** this and fall back to deterministic logic. `llm_fix_tool` lets it propagate to `fix_suggestion_agent` which degrades to `suggestion_source="none"`.

---

## 11. How `logging_utils.py` works

```python
logger = get_logger("auditor.nodes.orchestrator")
logger.info("orchestrator produced %d task(s)", len(output.tasks))
```

### `get_logger(name)`

1. Gets/creates a Python `logging.Logger` with that name (e.g. `"auditor.nodes.orchestrator"`)
2. Sets level from `settings.log_level` (e.g. `INFO`)
3. Attaches **two handlers** (only once per logger):
   - **StreamHandler** → prints to stdout with timestamp, logger name, level, message
   - **`_JsonlHandler`** → appends one JSON line per log to `logs/run_YYYYMMDD_HHMMSS.jsonl`

### `_JsonlHandler`

Each log record becomes:

```json
{"timestamp": "2026-07-09 12:00:00", "logger": "auditor.nodes.orchestrator", "level": "INFO", "message": "orchestrator produced 3 task(s), execution=parallel"}
```

### `get_run_log_path()`

Returns the JSONL file path for this run (stored in state as `run_log_path`).

### `logger.propagate = False`

Prevents duplicate logs bubbling to the root logger.

---

## 12. Why is `state.py` not under `models/`?

`state.py` defines `AuditState` — a **`TypedDict`**, not a Pydantic `BaseModel`.

| | `models/*.py` | `state.py` |
|---|---------------|------------|
| Type | Pydantic `BaseModel` | `TypedDict` |
| Purpose | Validate **one object** at a boundary | Describe **the whole graph bag** LangGraph merges |
| Values | Strongly typed fields | Mostly `dict` / `list[dict]` (serialized between nodes) |
| Used by | Tools, LLM structured output | LangGraph `StateGraph(AuditState)` |

**Why TypedDict for state:**

LangGraph nodes return **partial updates** (`{"current_batch": {...}}`), not full state objects. Keys are optional (`total=False`). Findings flow as plain dicts until a node explicitly does `Finding(**f)`.

Putting `AuditState` in `models/` would suggest it's validated like `Finding` — it isn't. Separation is intentional: **models = validated domain objects**, **state = pipeline wire format**.

---

## 13. Why some tools have `@tool` and some do not

This repo has **two layers** of tools:

### Layer A — Plain Python functions (no `@tool`)

Called **directly by Python code**. The LLM never sees them.

| Function | Called by |
|----------|-----------|
| `run_ruff`, `run_eslint`, `run_semgrep` | `static_analysis_tool` / `security_scan_tool` |
| `run_static_analysis`, `run_security_scan` | `@tool` wrappers |
| `run_git_history` | `git_history_tool` |
| `get_diff` | CLI / graph entry |
| `get_tool_autofix`, `suggest_fix_llm` | `fix_suggestion_agent` |

### Layer B — `@tool` decorated functions

Wrapped for **LangChain ReAct agents**. The LLM can choose to call them.

| `@tool` function | Sub-agent |
|------------------|-----------|
| `static_analysis_tool` | static_analysis |
| `security_scan_tool` | security_scan |
| `git_history_tool` | git_history |

**Why the split:**

- Subprocess logic (`run_ruff`) stays testable without LangChain
- `@tool` adds metadata (name, description, JSON schema for args) so the ReAct agent knows how to invoke it
- `repo_path` / `timeout` are **not** LLM arguments — read from `context.py` inside the `@tool` function

---

## 14. Each tool explained with examples

### `diff_tool.get_diff`

**Command:**
```bash
git diff --name-status main feature
git diff -U0 main feature
```

**Example:** PR changes `app.py` lines 1–3.

**Output:** `DiffResult(changed_files=[ChangedFile(path="app.py", language="python", added_lines=[1,2,3], ...)])`

---

### `ruff_tool.run_ruff`

**Command:**
```bash
ruff check --output-format=json app.py
```

**Example:** `import os` unused on line 1.

**Output:** `Finding(file="app.py", line=1, rule_id="F401", source_tool="ruff", severity="warning")`

---

### `eslint_tool.run_eslint`

**Command:**
```bash
eslint --format json app.js
```

**Example:** unused variable on line 5.

**Output:** `Finding(file="app.js", line=5, rule_id="no-unused-vars", source_tool="eslint")`

---

### `semgrep_tool.run_semgrep`

**Command:**
```bash
semgrep --config=p/security-audit --json app.py
```

**Example:** dangerous `subprocess` call on line 12.

**Output:** `Finding(file="app.py", line=12, rule_id="python.lang.security...", source_tool="semgrep", severity="warning")`

---

### `static_analysis_tool` (ReAct-facing)

Partitions paths → calls `run_ruff` + `run_eslint` → returns JSON string:

```json
{"findings": [...], "errors": []}
```

---

### `security_scan_tool` (ReAct-facing)

Filters to `.py/.js/.ts` → `run_semgrep` → JSON string.

---

### `git_history_tool` (ReAct-facing)

**Commands:**
```bash
git log -L 12,14:app.py -s --max-count=10 --pretty=format:%s
# fallback:
git log --follow -s --max-count=10 --pretty=format:%s -- app.py
```

**Example:** 6 commits, 2 with "fix" in subject.

**Output:**
```json
{
  "signals": [{
    "file": "app.py",
    "touch_count": 6,
    "fix_commit_count": 2,
    "risk_note": "recurring fix history"
  }],
  "errors": []
}
```

---

### `autofix_tool.get_tool_autofix`

**Ruff command (preview only, never writes disk):**
```bash
ruff check --fix --diff --select F401 app.py
```

**Semgrep:** reads `extra.fix` from stored raw JSON — no subprocess.

**Output:** diff text or `None`.

---

### `llm_fix_tool.suggest_fix_llm`

No shell command. Reads a **10-line code window** around the finding, asks Gemini for `_LlmFixOutput`, wraps as `FixSuggestion(finding_id=finding.id, suggestion_source="llm_suggested", ...)`.

---

## 15. What is `@tool`? (not `@command`)

There is **no `@command` decorator** in this repository. You may have meant one of these:

### `@tool` (LangChain) — **this is what we use**

```python
from langchain_core.tools import tool

@tool
def static_analysis_tool(file_paths: list[str]) -> str:
    """Run static analysis ..."""
    return json.dumps(...)
```

Registers the function as an **LLM-callable tool** in a ReAct agent. LangChain reads the docstring + type hints to build the tool schema.

### Python type annotations (`-> str`, `: list[str]`)

Not decorators — they describe types for humans, IDEs, and Pydantic/LangChain.

### `@` in other frameworks

Some CLIs use `@click.command()` or `@app.command()` — **not used here**. Our CLI is in `cli.py` without those patterns.

---

## Quick reference: data flow

```
get_diff
  → orchestrator_node (OrchestratorOutput)
  → run_batch_node (ReAct + @tool functions)
  → synthesizer_node (static_findings, security_findings, git_history_signals)
  → aggregator_node (AggregatedFinding with id)
  → fix_suggestion_agent (FixSuggestion by finding_id)
  → writer_node (WriterOutput + markdown report)
```
