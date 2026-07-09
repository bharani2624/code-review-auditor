# RSE Technical Round 1 — Interview Prep (Code Review Auditor)

> **Project:** [code-review-auditor](.) — multi-agent, tool-grounded code review pipeline  
> **Language:** Python 3.11+ (primary; no C++ in this repo)  
> **Stack:** LangGraph, LangChain, Pydantic, Typer, subprocess tools (ruff, eslint, semgrep, git)  
> **Tests:** 75 pytest cases · **Commits:** 7 phased commits (Jul 7–9, 2026) · **Source files:** ~40 Python modules

Use this doc to prepare for Rapyuta Robotics RSE Technical Round 1. Every answer is written **for this project specifically**, following the panel’s rule: explain what happens **behind the screen**, not just what the user sees.

---

## Table of contents

1. [30-second elevator pitch](#1-30-second-elevator-pitch)
2. [2-minute walkthrough (end-to-end)](#2-2-minute-walkthrough-end-to-end)
3. [What the panel looks for — how this repo answers it](#3-what-the-panel-looks-for--how-this-repo-answers-it)
4. [Previously asked questions — full answers](#4-previously-asked-questions--full-answers)
5. [Technologies not used (honest redirects)](#5-technologies-not-used-honest-redirects)
6. [Live demo script](#6-live-demo-script)
7. [Code to open if they ask “show me”](#7-code-to-open-if-they-ask-show-me)
8. [Hardest problems & trade-offs](#8-hardest-problems--trade-offs)
9. [If I had more time](#9-if-i-had-more-time)
10. [Pre-interview checklist](#10-pre-interview-checklist)

---

## 1. 30-second elevator pitch

> “I built a **Python CLI** that reviews a git diff or GitHub PR using a **LangGraph pipeline**. The key design choice is **tool-groundedness**: every finding must come from a real subprocess tool — ruff, eslint, semgrep, or `git log` — not from the LLM guessing. The LLM only **orchestrates** which tools run and **narrates** results in markdown. I enforce that in code by extracting findings only from `ToolMessage` payloads, with an adversarial unit test. The pipeline deduplicates cross-tool hits, scores confidence using git-history risk signals, suggests fixes (deterministic autofix first, LLM second), and writes a JSONL audit log for every run.”

---

## 2. 2-minute walkthrough (end-to-end)

**Surface (avoid stopping here):** “You run `code-review-auditor` and get a markdown report.”

**Behind the screen (do this):**

```
User runs CLI
    │
    ▼
get_diff()  ── subprocess: git diff --name-status + git diff -U0
    │          → ChangedFile list with exact added/removed line numbers
    ▼
LangGraph invoke(AuditState)
    │
    ├─ orchestrator_node
    │     Gemini reads changed-files JSON from prompt
    │     Returns OrchestratorOutput: which sub-agents + task strings
    │     Fallback: rule-based batch if LLM fails
    │     Contract: inject missing sub-agents if code files exist
    │
    ├─ run_batch_node (ThreadPoolExecutor — parallel)
    │     For each task: ReAct sub-agent (Gemini + one @tool)
    │       static_analysis_tool → run_ruff + run_eslint
    │       security_scan_tool   → run_semgrep
    │       git_history_tool     → git log -L / git log --follow
    │     Extract findings ONLY from ToolMessage JSON (not agent prose)
    │
    ├─ synthesizer_node (pure Python)
    │     Route tool_findings → static_findings, security_findings, git_history_signals
    │
    ├─ aggregator_node (pure Python)
    │     Merge same (file, line) across tools → AggregatedFinding + confidence
    │
    ├─ fix_suggestion_agent (Python + optional LLM)
    │     Try ruff --fix --diff / semgrep extra.fix first
    │     Else scoped Gemini call per finding
    │
    └─ writer_node
          Gemini: summary + per-finding explanations (WriterOutput)
          Python: markdown tables, severity sort, fix labels (deterministic)
    │
    ▼
Print report_markdown to stdout (+ optional --output file, JSONL log)
```

**My role:** Solo author — architecture, all nodes, tools, tests, CI workflow, docs. Built in phases over ~3 days with iterative commits (not a one-shot dump).

---

## 3. What the panel looks for — how this repo answers it

| Panel signal | How this project demonstrates it |
|--------------|-----------------------------------|
| **Code backs resume** | Real Python in `src/auditor/`; runnable CLI; 75 tests; fixture repo with intentional bugs |
| **Python in code** | Entire pipeline is Python; subprocess wraps industry tools |
| **Sustained / iterated commits** | 7 commits across Jul 7–9: scaffold → tools → orchestrator → aggregator → CLI → GitHub |
| **Substantial systems work** | Multi-agent graph, parallel execution, ContextVar threading, CI, Pydantic contracts |
| **Honest ownership** | README states trade-offs (LLM required for sub-agents); docs list real bugs found in E2E |
| **Explain “why”** | Every major choice documented in README + `docs/code-review-auditor-plan.md` |

**Be upfront about gaps:**

- No C++ in this repo (RSE role often values C++; mention other projects or willingness to learn).
- GitHub Actions workflow is built but was not live-fired without a remote (documented in plan).
- Sub-agents need an LLM API key today — deterministic tool-only mode would be a future improvement.

---

## 4. Previously asked questions — full answers

### Walk me through your project. / Explain your project end-to-end.

See [§2](#2-2-minute-walkthrough-end-to-end). Start with the **problem** (black-box AI reviewers), then the **bet** (tool-grounded findings), then the **pipeline stages** in order.

---

### What problem does your project solve?

Most AI code review tools are a **single model reading a diff** — fast, but you cannot tell if a finding came from real static analysis or model pattern-matching. There is no audit trail when someone asks “why was this flagged?”

This project solves **trust and traceability**:

- Every finding links to tool `raw` JSON (ruff/eslint/semgrep output).
- Findings cannot leak from LLM prose — only from `ToolMessage` payloads.
- Fix suggestions are labeled: deterministic tool patch vs AI-suggested.
- Every run logs to `run_logs/run_<timestamp>.jsonl`.

---

### What is your role in the project?

**Sole builder:** designed the LangGraph architecture, implemented all nodes/tools/models, wrote 75 tests, Typer CLI, GitHub Actions workflow, fixture demo repo, and documentation. No tutorial clone — phased build documented in `docs/code-review-auditor-plan.md`.

---

### How did you implement this project? / How does this particular functionality work?

**Entry point:** `src/auditor/cli.py` (Typer).

1. Resolve `base`/`head` refs (local branch, flags, or GitHub PR via PyGithub).
2. `get_diff()` → `DiffResult`.
3. `build_graph().invoke(initial_state)`.
4. Print `report_markdown` or `--json` output.

**Example — static analysis path:**

```
orchestrator writes task: 'Run on these files: ["app.py"]'
    → run_batch spawns static_analysis ReAct agent
    → agent calls static_analysis_tool(file_paths=["app.py"])
    → run_static_analysis partitions .py → run_ruff
    → subprocess: ruff check --output-format=json app.py
    → parse JSON → Finding objects → JSON string in ToolMessage
    → run_batch extracts tool_findings from ToolMessage only
    → synthesizer → static_findings list in state
```

---

### Explain the logic behind your implementation.

**Core invariant:** *Tools find issues; LLM orchestrates and narrates — never blended.*

Enforcement points:

1. **`run_batch_node`:** loop messages; only `json.loads(ToolMessage.content)["findings"]` counts.
2. **`aggregator_node`:** deterministic dedupe by `(file, line)` — no LLM.
3. **`writer_node`:** markdown structure built in Python; LLM only fills explanations.

---

### What is the architecture of your project? / Why did you choose this architecture?

**Pattern:** LangGraph `StateGraph` with shared `AuditState` (TypedDict).

| Node | LLM? | Responsibility |
|------|------|----------------|
| orchestrator | Yes (+ fallback) | Plan which sub-agents run |
| run_batch | Yes (per sub-agent) | Execute ReAct agents in parallel |
| synthesizer | No | Route results to typed state keys |
| aggregator | No | Dedupe + confidence |
| fix_suggestion_agent | Optional | Autofix then LLM |
| writer | Yes (prose only) | Report narrative |

**Why LangGraph vs a single script?**

- Clear stage boundaries — each node is testable in isolation.
- Conditional routing (tasks vs no tasks).
- Matches production agent patterns (author’s `niti-agents` experience).
- Room to add re-investigation loop later (edge exists, unused today).

**Why ReAct sub-agents vs direct `run_ruff()` calls?**

- LLM can filter file lists per capability (e.g. skip markdown).
- Mirrors real multi-agent systems.
- **Trade-off:** requires API key; would add a `--no-llm` direct-tool path if rebuilding.

---

### How do different components interact?

Data flows through **`AuditState`** keys:

```
diff_result → current_batch → completed_batches
  → static_findings / security_findings / git_history_signals
  → aggregated_findings → fix_suggestions → report_markdown
```

Cross-cutting:

- **`context.py`:** `ContextVar` for `repo_path` and `timeout` (set per thread in `run_batch`).
- **`constants.py`:** shared severity ranks, sub-agent names, extension lists.
- **`get_llm()`:** single factory for Gemini or Groq.

---

### Why did you use this parameter? / Why this approach?

| Choice | Why |
|--------|-----|
| `temperature=0.0` on structured LLM calls | Reproducible orchestration/writer/fix output |
| `ThreadPoolExecutor` not `asyncio` | CLI calls `graph.invoke()` synchronously; threads avoid nested event-loop issues |
| Commit **SHAs** for PR review (CI + `--pr`) | Branches move; SHAs are exact |
| `fetch-depth: 0` in GitHub Actions | `git log -L` needs full history |
| `Field(default_factory=list)` in Pydantic | Avoid shared mutable list default bug |
| JSON **string** return from `@tool` functions | `run_batch` controls `json.loads` — predictable deserialization |
| `OrchestratorOutput` in `with_structured_output` | Schema contract for LLM response — not “empty input” |

---

### What are the alternatives you considered? / Why did you not use another approach?

| Alternative | Why not (for this project) |
|-------------|---------------------------|
| Single LLM reads diff end-to-end | No tool traceability; hallucinated findings |
| Direct Python calls to tools (no ReAct) | Simpler, but less flexible orchestration; planned as `--no-llm` mode |
| `asyncio.gather` for parallel batch | Sync CLI; thread pool is simpler |
| Celery / Redis job queue | Overkill for CLI-scale; no multi-user server yet |
| FastAPI web server | Out of scope — CLI + GitHub Actions first |
| Store findings in PostgreSQL | Stateless CLI; JSON/JSONL sufficient for portfolio |

---

### What difficulties did you face? / How did you resolve them?

1. **Gemini rejected orchestrator call (“contents are required”)**  
   - **Cause:** Only `SystemMessage`, no user turn.  
   - **Fix:** Added `HumanMessage("Decide the batch...")`.

2. **Gemini `content` as list of blocks, not string**  
   - **Cause:** `TaskResult.content: str` validation failed.  
   - **Fix:** `_stringify_content()` in `run_batch_node`.

3. **ContextVar invisible across `ThreadPoolExecutor` threads**  
   - **Cause:** Set `repo_path` in main thread before spawning workers.  
   - **Fix:** `set_repo_path()` / `set_tool_timeout()` **inside** `_run_task` on each worker thread.

4. **LLM prose claiming findings tools didn’t return**  
   - **Fix:** Tool-groundedness extraction + adversarial test in `test_run_batch_node.py`.

5. **Ruff absolute paths breaking cross-tool dedupe**  
   - **Fix:** `os.path.relpath()` in `ruff_tool.py`.

---

### What trade-offs did you make?

| Gained | Paid |
|--------|------|
| Tool-grounded trust | LLM API required for sub-agents to run |
| ReAct flexibility | More latency + cost than direct subprocess |
| Parallel sub-agents | Thread safety requires per-thread ContextVar |
| Rich markdown report | Writer LLM call adds another API dependency |
| Graceful degradation on missing tools | Empty findings vs hard fail — user must read errors |

---

### If you had to implement this again, what would you do differently?

1. Add **`--no-llm` mode** — orchestrator uses rules; `run_batch` calls `run_static_analysis` directly.
2. **Live-test GitHub Actions** on a public remote before the interview.
3. **Cache tool results** per `(repo, base, head, file)` for faster re-runs.
4. **Structured report output** (SARIF) for IDE integration.
5. Split LLM provider config earlier (Groq for CI rate limits — already added).

---

### How can you scale this project? / Increased users or data?

**Today:** single-machine CLI, one PR at a time.

**Scale paths:**

| Dimension | Approach |
|-----------|----------|
| **More PRs** | Queue jobs (GitHub Actions matrix, or Celery workers per repo) |
| **Larger diffs** | Cap files per batch; shard by directory; stream diff parsing |
| **More tools** | Register in `WORKER_TOOLS`; extend `static_analysis_tool` partition logic |
| **Rate limits** | Groq for CI; cache subprocess results; batch semgrep |
| **Multi-tenant** | Already have `context.py` pattern — extend like `tenant_id` in niti-agents |

Bottleneck today: **LLM + subprocess latency per sub-agent**, not Python graph overhead.

---

### What improvements can be made?

- Deterministic no-LLM fast path
- SARIF / GitHub Checks API instead of PR comment only
- Incremental review (only changed hunks since last run)
- C++ support (clang-tidy) for RSE-relevant repos
- Persistent graph checkpointing (Postgres) for long-running audits
- Stronger semgrep autofix integration

---

### Can you show the source code? / Explain this piece of code.

See [§7](#7-code-to-open-if-they-ask-show-me). Best “wow” files:

- `run_batch_node.py` — ToolMessage extraction
- `aggregator_node.py` — dedupe + confidence
- `tests/test_run_batch_node.py` — adversarial hallucination test

---

### Why did you write the code this way?

- **Pydantic models** at boundaries — validate tool JSON and LLM structured output.
- **TypedDict for state** — LangGraph partial updates; don’t over-validate mid-pipeline.
- **Plain functions + thin `@tool` wrappers** — subprocess logic testable without LangChain.
- **Contract enforcement in orchestrator/writer** — if LLM omits a sub-agent or explanation, inject deterministic fallback (defensive design).

---

### How well do you understand the code and logic?

Point to: 75 tests you wrote, real bugs documented in plan (Gemini message shape, ContextVar threading), and ability to trace one finding from `ruff` JSON → `AggregatedFinding.id` → `FixSuggestion.finding_id` → writer markdown section.

---

### Explain your GitHub personal project.

Public repo (ensure link works in incognito). **Not** a tutorial clone — custom LangGraph design, original tests, phased commits. `examples/sample_bad_repo` is a **fixture** with intentional F401/security issues for demo.

---

### What technologies have you used?

| Layer | Technology | Role |
|-------|------------|------|
| Language | **Python 3.11+** | Entire pipeline |
| Orchestration | **LangGraph** | State machine / graph |
| LLM integration | **LangChain** + Gemini / Groq | Structured output, ReAct agents |
| Validation | **Pydantic v2** | Finding, AggregatedFinding, OrchestratorOutput, etc. |
| CLI | **Typer** | `code-review-auditor` command |
| Config | **pydantic-settings** | Env vars / `credentials/.env` |
| Static analysis | **ruff**, **eslint** (subprocess) | Lint findings |
| Security | **semgrep** (subprocess) | Security ruleset `p/security-audit` |
| History | **git** CLI (subprocess) | `git log -L`, `--follow` |
| GitHub | **PyGithub** | Resolve PR base/head SHAs |
| CI | **GitHub Actions** | PR review comment workflow |
| Testing | **pytest** | 75 unit/integration tests |

---

## 5. Technologies not used (honest redirects)

These appear in the panel’s generic question list but **are not in this project**. Answer honestly, then pivot.

### How did you implement FastAPI in your project?

**Not used.** This is a **CLI tool** (Typer), not a web server. HTTP is only via **PyGithub** for optional `--pr` resolution. If we added a web API, I’d use FastAPI for async endpoints queuing graph runs — but CLI + GitHub Actions matched the “review a PR” use case without operational overhead.

### Explain the HTTP requests used in your project.

| HTTP usage | Where |
|------------|-------|
| GitHub REST API | `PyGithub` in `github_integration.py` — `get_repo()`, `get_pull()` to read PR base/head SHAs |
| LLM provider APIs | LangChain `ChatGoogleGenerativeAI` / `ChatGroq` — HTTPS to Google/Groq |
| GitHub Actions | `gh pr comment` posts markdown report |

No custom REST server. No raw `requests` calls — PyGithub and LangChain handle HTTP.

### How did you implement JWT? / OAuth?

**Not used.** No user authentication — local CLI and CI with `GITHUB_TOKEN` / API keys from env secrets. Auth is **environment-based** (API keys, GitHub token), not session/JWT.

### What status codes did you use?

**Not applicable** for a CLI. For GitHub API errors, PyGithub raises exceptions (e.g. 404) which surface as CLI failures. In a future FastAPI layer, I’d return 200 for completed review, 422 for bad refs, 502 for tool failures.

### Which ORM did you use?

**None.** No database. State lives in LangGraph’s in-memory checkpointer for one run; output is markdown/JSON files and JSONL logs.

---

## 6. Live demo script

```bash
# 1. Activate env (if needed)
cd code-review-auditor
source .venv/bin/activate

# 2. Show help — it's a real CLI
code-review-auditor --help

# 3. Run against fixture repo (no API key → graceful empty report OR set GROQ_API_KEY for full run)
export LLM_PROVIDER=groq
export GROQ_API_KEY=...   # have this ready

code-review-auditor \
  --repo examples/sample_bad_repo \
  --base main \
  --head feature

# 4. Show JSON output
code-review-auditor --repo examples/sample_bad_repo --base main --head feature --json | head -40

# 5. Show audit log
tail -5 run_logs/run_*.jsonl

# 6. Run tests (proves you understand the code)
pytest tests/test_run_batch_node.py tests/test_aggregator.py -v
```

**While demo runs, narrate:** “Right now orchestrator is planning tasks… run_batch is calling ruff and semgrep in parallel… aggregator is merging findings on the same line…”

---

## 7. Code to open if they ask “show me”

| If they ask about… | Open this file | What to say |
|--------------------|----------------|-------------|
| Tool-groundedness | `src/auditor/nodes/run_batch_node.py` | “Only `ToolMessage` JSON becomes findings.” |
| Hallucination test | `tests/test_run_batch_node.py` | “Agent claims SQL injection; tool returned []; assert stays empty.” |
| Dedupe / confidence | `src/auditor/nodes/aggregator_node.py` | “Same file+line from ruff+semgrep → one AggregatedFinding.” |
| Orchestrator fallback | `src/auditor/nodes/orchestrator_node.py` | “LLM fails → `_rule_based_batch`; omitted sub-agent → injected.” |
| Thread + context | `src/auditor/context.py` + `run_batch_node._run_task` | “ContextVar set inside worker thread, not main.” |
| Graph wiring | `src/auditor/graph.py` | “Six nodes, conditional edges after orchestrator/batch.” |
| Subprocess ruff | `src/auditor/tools/ruff_tool.py` | “Real `ruff check --output-format=json`; exit 1 is success.” |
| CI | `.github/workflows/review.yml` | “Same CLI; posts report as PR comment; uploads JSONL artifact.” |

---

## 8. Hardest problems & trade-offs

**Hardest:** Making **parallel ReAct sub-agents** work with **ContextVar** — Python threads don’t inherit the main thread’s context. Debugging that required understanding that `set_repo_path()` had to live inside `_run_task`, not before `executor.map`.

**Second hardest:** **Structured output reliability** — Gemini message format quirks, retry wrapper in `llm_utils.py`, and contract enforcement when the model omits fields.

**Design trade-off I’m proud of:** Adversarial test proving LLM prose cannot become findings — enforced in code, not prompt engineering alone.

---

## 9. If I had more time

1. `--no-llm` deterministic path for CI without API keys  
2. Push to GitHub and verify Actions workflow live  
3. SARIF export for GitHub Code Scanning integration  
4. More languages (C++ / clang-tidy) for robotics codebases  
5. Performance: cache subprocess results per file hash  

---

## 10. Pre-interview checklist

- [ ] Repo is **public** on GitHub — open link in incognito  
- [ ] `code-review-auditor --repo examples/sample_bad_repo --base main --head feature` works with API key set  
- [ ] `pytest` passes (75 tests)  
- [ ] Can explain pipeline **without opening code** (2 min)  
- [ ] Can explain **one feature behind the screen** (e.g. run_batch ToolMessage extraction)  
- [ ] Honest about: no FastAPI/JWT/ORM; no C++ in this repo; LLM required for sub-agents today  
- [ ] Prepared to say “I’m not sure, but I’d check X” rather than guess  
- [ ] Commit history shows **iteration** (not single dump)  

---

## Quick reference: one finding’s journey

```
ruff subprocess → Finding(file="app.py", line=1, rule_id="F401")
    → tool_findings in TaskResult
    → static_findings in state
    → AggregatedFinding(id="app.py:1:F401", confidence=0.5)
    → FixSuggestion(finding_id="app.py:1:F401", suggestion_source="tool_autofix")
    → FindingExplanation(finding_id="app.py:1:F401", explanation="...")
    → Markdown section in report_markdown
```

---

## Related docs in this repo

- [README.md](../README.md) — architecture diagram, install, demo  
- [docs/faq-and-concepts.md](./faq-and-concepts.md) — Pydantic models, `@tool`, constants  
- [docs/code-review-auditor-plan.md](./code-review-auditor-plan.md) — phased build log and real bugs  
- [docs/subagent-architecture.md](./subagent-architecture.md) — ReAct sub-agent design  

---

*Good luck. Explain the machinery behind the report, be honest about trade-offs, and show the tests that prove your invariants.*
