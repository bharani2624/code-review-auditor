# Multi-Agent Code Review & Security Auditor — Granular Phase Plan & Progress Tracker

> **How to use this file:** each phase is broken into individual file/task checkboxes.
> `[x]` = done and verified on disk, `[ ]` = not started, `[~]` = planned/designed but
> not yet implemented in code. Pick up at the first unchecked box in the lowest-numbered
> incomplete phase. Full architectural rationale for each phase lives below its checklist;
> read that before implementing, don't just tick boxes blind.
>
> Companion doc: `docs/subagent-architecture.md` (full detail on the Phase 3.5 pivot).
> Original addendum source: `/Users/abd/Downloads/fix-suggestion-agent.md` (Phase 5).

---

## Status at a glance

| Phase | Name | Status |
|---|---|---|
| 1 | Repo scaffold + diff detection + Static Analysis Agent (ruff) | ✅ DONE |
| 2 | ESLint + Gemini-backed planner | ✅ DONE |
| 3 (superseded) | Semgrep + Git History as plain graph-node workers | ❌ superseded — do not implement as originally written |
| 3.5 | Orchestrator + `run_batch` + ReAct sub-agents + synthesizer | ✅ DONE |
| 4 | Aggregator (`AggregatedFinding`) | ✅ DONE |
| 5 | Fix Suggestion Agent | ✅ DONE |
| 6 | Writer node + full graph wiring | ✅ DONE |
| 7 | README + demo | ✅ DONE |
| 8 | GitHub Actions | ✅ DONE (built, not live-tested — no GitHub remote in this environment) |

**Next concrete action:** none remaining from the original 8-phase plan. All phases built. The one open item is pushing this repo to a real GitHub remote to actually fire Phase 8's workflow for the first time — see Phase 8's Verification section.

---

## Context (read once)

Standalone portfolio project for a job interview: a LangGraph orchestrator-based
multi-agent system that reviews a git diff/PR by delegating to specialist agents,
each grounded in a real subprocess-based tool (ruff, eslint, semgrep, git log/blame)
rather than pure LLM inference. Pitch: **"tool-grounded findings + full audit trail"**
vs. black-box single-model reviewers like Gemini Code Assist.

Repo: `/Users/abd/code-review-auditor` (sibling to `niti-agents`, `causal-engine`).
Internal structure mirrors `niti-agents`: `config/` (settings), `src/auditor/` with
`nodes/` (pure orchestration) / `workers/` (tool-calling agents) / `tools/` (subprocess
implementations) / `models/` (Pydantic contracts) / `prompts/` (external files + loader).
`credentials/` folder (gitignored) instead of a root `.env`. Dispatch-by-capability
`ToolRunner` (never dispatch by underlying binary name).

New pieces with **no niti-agents precedent** (don't force-fit mirroring onto these):
Typer CLI, subprocess `ToolRunner`, `MemorySaver` checkpointer, GitHub Actions.

---

## Phase 1 — Repo scaffold + diff detection + Static Analysis Agent (ruff) ✅ DONE

**Goal:** `python review.py --repo <path> --base main --head <branch>` runs a graph
(`planner → static_analysis_agent → writer_stub`) and prints typed findings parsed
from a real `ruff check --output-format=json` run against changed Python files.

- [x] `config/settings.py` + `config/__init__.py`
- [x] `credentials/.env.example`, `credentials/.gitkeep`, `credentials/.env` (gitignored)
- [x] `.gitignore` (excludes `credentials/.env`, `run_logs/`, `.venv/`)
- [x] `src/auditor/logging_utils.py` — `get_logger(name)`, JSONL file handler
- [x] `src/auditor/models/diff.py` — `ChangedFile`, `DiffResult`
- [x] `src/auditor/models/findings.py` — unified `Finding` + `ToolRunResult` (see amendments below)
- [x] `src/auditor/models/plan.py` — `FileAgentPlan`, `PlannerOutput` (retired by Phase 3.5, not yet removed from disk)
- [x] `src/auditor/state.py` — `AuditState(TypedDict, total=False)`
- [x] `src/auditor/tools/diff_tool.py` — `get_diff()` via subprocess, hunk parsing
- [x] `src/auditor/tools/ruff_tool.py` — `run_ruff()`
- [x] `src/auditor/tools/tool_runner.py` — `ToolRunner` dispatch class
- [x] `src/auditor/workers/static_analysis_agent.py` (Phase 3.5 will retire this)
- [x] `src/auditor/nodes/planner_node.py` (Day 1 rule-based version; superseded by Phase 2, then Phase 3.5)
- [x] `src/auditor/graph.py` — `planner → static_analysis_agent → writer_stub → END`
- [x] `review.py` — Typer CLI
- [x] `pyproject.toml`, `requirements.txt`
- [x] `examples/sample_bad_repo/` — git repo w/ `app.py` F401 violation
- [x] `tests/test_diff_tool.py`, `tests/test_ruff_tool.py`

**Exit criteria (all met):** CLI runs end-to-end; findings fully typed + traceable
(`raw` holds original ruff JSON); missing ruff degrades gracefully; JSONL audit log
has real entries; tests pass.

---

## Phase 2 — ESLint (JS/TS) + Gemini-backed planner ✅ DONE

**Goal:** worker calls one `ToolRunner.run("static_analysis", file_paths)` — the
ruff-vs-eslint choice is made internally by file extension inside the tool layer,
never by the worker. Planner's per-file routing is now Gemini-backed
(`.with_structured_output(PlannerOutput)`), same contract shape as Phase 1's
rule-based version.

- [x] `src/auditor/models/findings.py` — `EslintFinding`/`EslintRunResult` (later unified, see amendments)
- [x] `src/auditor/tools/eslint_tool.py` — `run_eslint()`, same failure taxonomy as ruff
- [x] `src/auditor/tools/static_analysis_tool.py` — `run_static_analysis()`, the one place that knows ruff↔`.py`, eslint↔`.js/.ts`
- [x] `src/auditor/tools/tool_runner.py` — `"static_analysis"` branch added
- [x] `src/auditor/workers/static_analysis_agent.py` — rewritten to call unified tool, no per-language branching
- [x] `src/auditor/llm.py` — `get_llm()`, tenant-free
- [x] `src/auditor/llm_utils.py` — `invoke_structured_with_retry()` (1 retry, new pattern — niti-agents has no live retry loop, only dead code in `src/utils/retry.py`)
- [x] `src/auditor/prompts/loader.py` — `load_node_prompt(name)`, mirrors niti-agents' one-function-per-scope shape
- [x] `src/auditor/prompts/nodes/planner.xml`
- [x] `src/auditor/nodes/planner_node.py` — Gemini + retry + `_rule_based_plan` fallback + `model_copy` contract enforcement for omitted files
- [x] `config/settings.py` — `gemini_api_key`, `gemini_model`
- [x] `examples/sample_bad_repo/app.js`, `eslint.config.js`
- [x] `tests/test_eslint_tool.py`, `tests/test_planner_node.py`

**Exit criteria (all met):** unified static-analysis dispatch invisible to worker;
planner Gemini-backed with graceful no-API-key fallback; eslint degrades gracefully;
tests pass alongside Phase 1 suite (14/14 passing as of last run).

### Post-Phase-2 amendments (already reflected in code)

- [x] `RuffFinding`/`RuffRunResult`/`EslintFinding`/`EslintRunResult` unified into one
  `Finding` (`file, line, column, rule_id, message, severity, source_tool: Literal["ruff","eslint"], raw`)
  and one `ToolRunResult` (`ok, findings, skipped_reason, raw_stdout, exit_code`) in
  `models/findings.py`. `rule_code` → `rule_id`.
- [x] `prompts/nodes/planner.txt` → `planner.xml` — XML chosen over markdown/plain-text
  specifically for injection-resistance against adversarial PR/diff content (an
  explicit `<changed_files>` envelope + `<security_note>` is a stronger boundary than
  prose transitions). `loader.py` now looks for `.xml`.
- [x] `config/settings.py`: `ruff_timeout_seconds` → `static_analysis_timeout_seconds`.

---

## Phase 3 (original) — Semgrep + Git History as plain workers ❌ SUPERSEDED

This phase was fully planned (semgrep_tool.py, security_scan_tool.py,
git_history_tool.py, two new plain worker-node files, parallel fan-out in
`graph.py`) but **do not implement it in this shape** — Phase 3.5 below replaces
the "workers are graph nodes calling `ToolRunner` directly" design with
"workers are ReAct sub-agents dispatched by an orchestrator." The **tool-layer
files** planned here (`semgrep_tool.py`, `security_scan_tool.py`,
`git_history_tool.py`, `models/history.py::GitHistorySignal`) are still needed —
they get consumed differently (as `@tool`-wrapped functions called by ReAct
agents, not called directly by plain worker functions). Kept here only for the
underlying tool-implementation detail; skip straight to Phase 3.5 for the
actual build checklist.

<details>
<summary>Original detail (tool implementations still valid, wiring is not)</summary>

- `models/findings.py`: widen `Finding.source_tool` to `Literal["ruff","eslint","semgrep"]`
- `models/history.py` (new): `GitHistorySignal` (file, line_ranges, touch_count, fix_commit_count, risk_note, raw_commit_subjects) — deliberately NOT folded into `Finding`
- `tools/semgrep_tool.py`: `run_semgrep()`, config `p/security-audit`, accept exit 0/1, longer default timeout
- `tools/security_scan_tool.py`: `run_security_scan()` wrapper (room for a 2nd scanner later)
- `tools/git_history_tool.py`: `run_git_history()`, `_group_contiguous()` helper, `git log -L {start},{end}:{file} --follow -s --pretty=format:%s` (verify `-L`+`-s` behavior at implementation time; fall back to whole-file log if needed), `fix_commit_count` via regex `\b(fix|bug|revert|hotfix)\b`
- `config/settings.py`: `security_scan_timeout_seconds` (60), `git_history_timeout_seconds` (15), `git_history_max_commits` (10)
- `requirements.txt`: `semgrep>=1.45`
- `examples/sample_bad_repo/`: semgrep-flaggable snippet + a few extra commits (one `fix:`-prefixed) touching the same line

</details>

---

## Phase 3.5 — Orchestrator + `run_batch` + ReAct Sub-Agents + Synthesizer ✅ DONE

**Confirmed via direct investigation of niti-agents**' actual
`src/agents/orchestration/graph.py`, `nodes/orchestrator_node.py`,
`nodes/batch_node.py`, `workers/factory.py`, `graphs/react.py`,
`prompts/workers/ads.txt`. User explicitly chose to adopt this pattern fully
(option "b"): sub-agents become real ReAct LLM agents with their own prompts,
not deterministic tool-wrapper functions called directly by plain nodes.

**Tool-groundedness safeguard (the one rule that makes this trade-off acceptable):**
> The `Finding`/`GitHistorySignal` data that ends up in state must be extracted
> from the tool's raw return value captured in each sub-agent's `ToolMessage`
> history — never from the LLM's own prose summary. The LLM's role is "decide
> to call the tool, with what arguments, and narrate a summary"; the actual
> structured data is still 100% tool-produced.

### New graph topology

```
                    ┌─────────────────────────┐
                    ▼                         │
   entry → orchestrator_node ──(has tasks)──→ run_batch_node
                    │                         │
                    │ (done, no more batches)  │ (loop back if not done)
                    ▼                         │
              synthesizer_node ←───────────────┘ (done=True)
                    │
                    ▼
              writer_stub (Phase 6: writer_node) → END
```

For our scope, `done` will realistically always be `True` after the first batch
(no iterative re-investigation need like niti-agents' RCA workers). The loop-back
edge is kept structurally (matches niti-agents' shape, room for future adaptive
re-scan) but isn't expected to fire — an intentional simplification, not a bug.

### Checklist

- [x] **`src/auditor/models/batch.py`** — `TaskSpec`, `OrchestratorOutput`, `TaskResult`. `PlannerOutput`/`FileAgentPlan` fully retired (`models/plan.py` deleted).
- [x] **`src/auditor/nodes/orchestrator_node.py`** (replaces `planner_node.py`, deleted) — Gemini + `invoke_structured_with_retry` + `_rule_based_batch` fallback, targeting `OrchestratorOutput`. Deviation from the original checklist wording: the LLM decides *which* sub-agents apply, but the exact `task` text (file lists / added-line JSON) is asserted via post-hoc contract enforcement — if the LLM's batch omits a sub-agent that has applicable code files, a deterministic task is injected for it, mirroring the old planner's per-file omission safety net.
- [x] **`src/auditor/nodes/run_batch_node.py`** — `ThreadPoolExecutor` used for parallel execution instead of `asyncio.gather` (the CLI calls `graph.invoke` synchronously, not from within an event loop, so threads avoid nested-loop issues while still calling out to the same sync `.invoke()` on each worker graph). Extracts `tool_findings` strictly from `ToolMessage` payloads (JSON-decoded), never from the final AIMessage's prose — verified with an adversarial test (`test_run_batch_node.py`) where the agent's final message claims a finding never returned by the tool.
- [x] **`src/auditor/nodes/synthesizer_node.py`** — mechanical, no LLM call, routes by `sub_agent` into `static_findings`/`security_findings`/`git_history_signals` + matching `*_errors`.
- [x] **`src/auditor/workers/react_agent.py`** — thin wrapper over `langgraph.prebuilt.create_react_agent`.
- [x] **`src/auditor/workers/factory.py`** — `get_worker_graph(sub_agent_id, repo_path, timeout)`. Takes `repo_path`/`timeout` as explicit params (not a module-level contextvar) since each CLI run has its own repo/timeouts — simpler and more testable than global state. **Superseded — see "Post-Phase-3.5 amendment" below: this became a plain `get_worker_graph(sub_agent_id)`, repo_path/timeout moved to `context.py`.**
- [x] **`src/auditor/tools/worker_tools.py`** — `WORKER_TOOL_BUILDERS: dict[str, Callable]` mapping each sub-agent id to a **builder function** (`build_static_analysis_tool(repo_path, timeout) -> BaseTool`), not a list of pre-built tool objects — each CLI run needs tools bound to that run's specific repo_path/timeout, so tools are constructed fresh per run rather than as module-level singletons. **Superseded — see below: this is now `WORKER_TOOLS`, a dict of already-`@tool`-decorated function lists, matching niti-agents' actual registry shape.**
- [x] **`@tool`-decorated builders**, thin wrappers around the *existing, unchanged* deterministic functions, each returning a **JSON string** (not a dict) so `run_batch_node` controls deserialization exactly rather than depending on LangChain's default stringification of a dict return value. **Superseded — see below: these are now direct top-level `@tool` functions, no builder wrapper.**
  - [x] `tools/static_analysis_tool.py::build_static_analysis_tool` → wraps `run_static_analysis(...)`
  - [x] `tools/security_scan_tool.py::build_security_scan_tool` → wraps `run_security_scan(...)`
  - [x] `tools/git_history_tool.py::build_git_history_tool` → wraps `run_git_history(...)`, takes `line_ranges: dict[str, list[int]]` as a second tool argument the agent must pass through verbatim
- [x] **`src/auditor/prompts/workers/static_analysis.xml`**, **`security_scan.xml`**, **`git_history.xml`** — tool-groundedness rules + untrusted-data security note in each.
- [x] **`src/auditor/graph.py`** (rewrite) — `orchestrator ⇄ run_batch → synthesizer → writer_stub → END`, `_route_after_orchestrator`/`_route_after_batch` conditional edges.
- [x] **`src/auditor/state.py`** — `current_batch`, `completed_batches` added.
- [x] **Retired**: `workers/static_analysis_agent.py` (deleted). `security_scanner_agent.py`/`git_history_agent.py` were never built (correctly skipped — their logic lives directly in the `@tool` builders).
- [x] `models/findings.py`: `Finding.source_tool` widened to `Literal["ruff","eslint","semgrep"]`
- [x] `models/history.py`: `GitHistorySignal`
- [x] `tools/semgrep_tool.py`, `tools/security_scan_tool.py`, `tools/git_history_tool.py` (incl. `_group_contiguous` helper) — `-L`+`-s` git log combo verified working against a real tmp repo in tests
- [x] `config/settings.py` + `credentials/.env.example`: `security_scan_timeout_seconds`, `git_history_timeout_seconds`, `git_history_max_commits`
- [x] `requirements.txt`: `semgrep>=1.45`
- [x] `examples/sample_bad_repo/`: added a `subprocess.run(cmd, shell=True)` snippet to `app.py` on `feature` (semgrep rule `python.lang.security.audit.subprocess-shell-true.subprocess-shell-true`) + a `fix:`-prefixed commit, giving 2 fix commits total on that file for a real "recurring fix history" git-history signal
- [x] **Removed as dead code (not in original checklist, found during implementation):** `src/auditor/tools/tool_runner.py` (`ToolRunner`). It was only ever called by the now-retired `static_analysis_agent.py`; nothing in the new architecture routes through it (workers call `run_*`/`build_*` functions directly). Extending it per the original checklist would have added dispatch code with no caller — deleted instead of carried forward.

### Tests

- [x] `tests/test_orchestrator_node.py` (replaces deleted `test_planner_node.py`) — happy path, retry-then-fallback, contract enforcement for an omitted sub-agent
- [x] `tests/test_run_batch_node.py` — tool-groundedness (adversarial prose vs. `ToolMessage` extraction), no-tool-call error path, worker-exception error path, sequential-execution path
- [x] `tests/test_synthesizer_node.py` — routing + error surfacing, empty-state case
- [x] `tests/test_semgrep_tool.py`, `tests/test_git_history_tool.py` (incl. a richer `tmp_git_repo_with_history` fixture in `conftest.py` with 2 fix commits on the same line)
- [x] existing `test_ruff_tool.py`, `test_eslint_tool.py` untouched and still green

**30/30 tests passing.**

### Verification (end-to-end) — all run for real, not simulated

- [x] Real `GEMINI_API_KEY`, ruff+semgrep on `PATH` (via activated `.venv`): full run against `sample_bad_repo` produced a real `ruff` F401 finding, a real `semgrep` `subprocess-shell-true` finding, and two real `git_history` signals (incl. `"recurring fix history"` for `app.py`) — orchestrator's own Gemini call succeeded (no fallback logged), all 3 sub-agents ran via genuine ReAct tool calls
- [x] Adversarial-prompt check: covered by `test_run_batch_node.py`'s hallucinated-finding test — confirmed only `ToolMessage`-sourced findings ever reach `tool_findings`
- [x] No `GEMINI_API_KEY` (forced empty): orchestrator logged the fallback and produced a rule-based batch; all 3 sub-agents then failed cleanly with `"GEMINI_API_KEY is not set"` captured as `TaskResult.error`, run still completed with an empty-findings JSON output — no crash. This is the trade-off below, now directly observed rather than just predicted.
- [x] Full suite green (30/30)

### Exit criteria

- [x] Topology matches niti-agents' confirmed shape
- [x] Sub-agents are genuine ReAct agents, each with its own prompt, each bound to exactly one capability tool
- [x] `Finding`/`GitHistorySignal` always traceable to a `ToolMessage` payload, enforced in code (`run_batch_node`'s extraction), not just convention
- [x] Existing tool-level tests remain valid unchanged

### Two real bugs found and fixed during end-to-end validation (not present in the original plan text)

1. **Orchestrator's own Gemini call failed with `"contents are required."`** — `orchestrator_node` (like the old `planner_node` before it) invoked the structured LLM with only a `SystemMessage`, no user turn. Gemini rejects a request with no non-system message. Fixed by adding a short `HumanMessage("Decide the batch of sub-agent tasks for this diff.")` alongside the system prompt. This bug was invisible in unit tests (they mock `invoke_structured_with_retry` entirely) and only surfaced on a real API call — worth remembering if `writer_node`/`aggregator_node` add their own structured-output calls later.
2. **`TaskResult` validation crashed on Gemini's real response shape** — the final `AIMessage.content` from `ChatGoogleGenerativeAI` is a list of content blocks (`[{"type": "text", "text": ...}]`), not a plain string, so assigning it straight to `TaskResult.content: str` raised a Pydantic `ValidationError`. Fixed with a `_stringify_content()` helper in `run_batch_node.py` that normalizes both plain strings and content-block lists to text.

> **Trade-off, now directly confirmed (not just predicted):** this revision removes
> the no-API-key deterministic fallback for detection — running any sub-agent
> requires a working Gemini call. With no key, the run completes cleanly (no
> crash) but produces zero findings. Documented in `docs/subagent-architecture.md`'s
> "Trade-offs" section; still no decision from the user on whether a bypass/demo
> mode is wanted for the no-key case — revisit if a fully offline demo path matters.

### Post-Phase-3.5 amendment: tools are now direct `@tool` functions, matching niti-agents exactly

The original implementation above used `build_*_tool(repo_path, timeout)` factory
functions returning a `@tool`-decorated closure — repo_path/timeout were bound
via Python closure at call time, not exposed to the LLM. This worked, but on
inspection of niti-agents' *actual* tool files (`src/tools/metric_tools.py`,
`src/utils/tenant_context.py`) the real pattern is different: `@tool` is
applied directly to a top-level function, and per-request context (`tenant_id`)
is read from a `ContextVar` via `get_tenant_id()`, set once via `set_tenant_id()`
at the entry point — no builder/factory/closure layer at all.

Refactored to match:
- **`src/auditor/context.py`** (new) — `set_repo_path`/`get_repo_path`,
  `set_tool_timeout`/`get_tool_timeout`, `clear_context()`. Direct port of
  `tenant_context.py`'s shape (a `ContextVar`, a setter, a getter that raises a
  clear `RuntimeError` if read before being set).
- **`tools/static_analysis_tool.py`, `security_scan_tool.py`, `git_history_tool.py`**
  — `build_*_tool()` factories removed; `static_analysis_tool`, `security_scan_tool`,
  `git_history_tool` are now plain module-level functions decorated with `@tool`
  directly, reading `repo_path`/`timeout` from `context.py` instead of a closure.
- **`tools/worker_tools.py`** — `WORKER_TOOL_BUILDERS` (dict of builder callables)
  → `WORKER_TOOLS` (dict of tool-object lists), now a direct import-and-list of
  the already-decorated functions — matches niti-agents' `worker_tools.py` shape
  exactly (e.g. `METRICS_TOOLS = [discover_metrics, get_metric_data, ...]`).
- **`workers/factory.py::get_worker_graph`** — dropped the `repo_path`/`timeout`
  parameters entirely; just looks up `WORKER_TOOLS[sub_agent_id]`.

**A real concurrency gotcha caught while making this change (not present in
niti-agents, which doesn't have this problem):** niti-agents runs its ReAct
sub-agents via `asyncio.gather` inside a single event loop — `asyncio.Task`
automatically inherits a *copy* of the caller's `contextvars.Context`, so
setting `tenant_id` once at the entry point is visible everywhere. Our
`run_batch_node.py` runs parallel sub-agent tasks on **real OS threads** via
`ThreadPoolExecutor` (a deliberate Phase 3.5 simplification, since the CLI
calls `graph.invoke()` synchronously outside any event loop). A `ContextVar`
set in the main thread before submitting to the executor is **invisible**
inside those worker threads — each new OS thread starts with its own default
context, unlike an `asyncio.Task`. Naively setting `set_repo_path()` once in
`run_batch_node` before spawning the executor would have made every tool call
in the parallel path raise `RuntimeError: repo_path not set in context`.

Fixed by moving `set_repo_path()`/`set_tool_timeout()` calls *inside*
`_run_task()` itself — since `_run_task` is the function `executor.map()`
actually runs on each worker thread, calling the setters as its first two
lines means the getters further down the same call stack (same thread) see
the values just set. Verified two ways: (1) `tests/test_context.py::test_contextvar_set_in_main_thread_is_invisible_to_a_new_thread`
proves the underlying gotcha directly (sets a value in the main test thread,
spawns a real `threading.Thread`, confirms `get_repo_path()` raises inside
it); (2) ran `run_batch_node` for real (not mocked) with all 3 sub-agents in
`execution="parallel"` against `sample_bad_repo` — the `git_history` sub-agent's
real tool call succeeded (`error: None`, 1 real signal returned) while the
other two hit an unrelated Gemini quota error, proving the per-thread context
value was correctly visible to a genuinely concurrent tool call, not just in
a single-threaded test.

- [x] `tests/test_context.py` (new) — unset-raises for both getters, set-then-get
  round-trip in the same thread, and the cross-thread-invisibility proof above. 4/4 passing.
- [x] `tests/test_run_batch_node.py` — updated the one `get_worker_graph` mock's
  call signature (now takes only `sub_agent`, no `repo_path`/`timeout`); no
  behavioral test changes needed since the mock replaces `get_worker_graph`
  entirely regardless of its real signature.

**60/60 full suite passing after this refactor.**

---

## Phase 4 — Aggregator ✅ DONE

- [x] `src/auditor/models/findings.py` (extended, not a new file) —
  **`AggregatedFinding`** (deliberately not named `Finding`): `id` (`f"{file}:{line}:{'-'.join(rule_ids)}"`,
  rule_ids sorted+deduped, `"none"` if a merged finding has no rule_id at all),
  `file`, `line`, `severity`, `message`, `source_tools: list[str]`, `confidence: float`,
  `category: Literal["style","security","other"]`, `raw_by_tool: dict[str, dict]`.
- [x] `src/auditor/nodes/aggregator_node.py` — `aggregate_findings()` (pure function,
  unit-testable without state) + `aggregator_node()` (state wrapper). Deterministic
  dedupe: groups by exact `(file, line)` (near-line fuzzy merging was **not**
  implemented — exact-line only, simpler and sufficient for this project's tools,
  which report precise line numbers). Confidence: per-tool base score
  (ruff/eslint 0.5, semgrep 0.6, summed and capped at 0.9) + git-history risk boost
  (+0.3 "recurring fix history", +0.15 "frequently modified"), final capped at 1.0.
  Category: `"security"` if semgrep contributed, else `"style"` if ruff/eslint did,
  else `"other"`. Severity: highest of the merged findings' severities. No LLM
  tie-breaker was implemented (out of scope for this pass — everything here is
  exact-line dedup, so there was no semantically-similar-but-different-line case
  to arbitrate).
- [x] `src/auditor/state.py`: `aggregated_findings: list[dict]` added.
- [x] `src/auditor/graph.py`: `aggregator` node inserted between `synthesizer` and
  `writer_stub` (`synthesizer → aggregator → writer_stub → END`).
- [x] `review.py`: CLI output switched from raw `static_findings`/`security_findings`
  to `aggregated_findings` (the per-tool raw lists are now an internal stage, not
  the user-facing output — matches the plan's intent that Phase 4 supersedes
  raw findings as the primary output shape).
- [x] `tests/test_aggregator.py` — cross-tool merge on same (file, line), distinct
  lines stay separate, category derivation (style vs security), confidence boost
  from git-history signal, confidence capped at 1.0, empty-input case. 6/6 passing.

### Real bug found and fixed during end-to-end validation

**Ruff reports absolute file paths in its JSON output regardless of `cwd`, while
semgrep and git-history both use repo-relative paths (whatever was passed in).**
This silently broke the aggregator's cross-tool dedup and git-history confidence
boost for every ruff finding — `grouped[(file, line)]` and `signals_by_file[file]`
lookups never matched because `"/Users/.../app.py"` != `"app.py"`. Confirmed
directly: before the fix, a ruff finding on a file with a "recurring fix history"
git-history signal got confidence `0.5` (no boost applied); after the fix, `0.8`.

Fixed in `src/auditor/tools/ruff_tool.py`: findings now normalize
`item["filename"]` via `os.path.relpath(item["filename"], repo_path)`, but only
when the path is absolute (`os.path.isabs(...)`) — guards against double-processing
if ruff's output format ever changes, and keeps the existing mocked-JSON tests
(which use relative paths in canned fixtures) passing unchanged. Added
`test_run_ruff_normalizes_absolute_filename_to_relative` to cover this explicitly.
Full suite (37/37) still green after the fix.

**Follow-up found later (start of Phase 5 work): eslint has the identical bug.**
`eslint --format json`'s `filePath` field is also absolute regardless of `cwd` —
confirmed empirically against a real local eslint install in
`examples/sample_bad_repo/node_modules/.bin/eslint`. Fixed the same way in
`src/auditor/tools/eslint_tool.py` (guarded `os.path.relpath` on `file_result["filePath"]`),
with `test_run_eslint_normalizes_absolute_filepath_to_relative` added and a real
end-to-end run against the local eslint binary confirming `finding.file == "app.js"`
(relative), not the absolute path. This meant the aggregator's cross-tool
dedup/confidence-boost bug applied to *any* JS/TS finding too, not just Python —
worth remembering if a third static-analysis tool is ever added: assume it also
reports absolute paths until proven otherwise.

### Verification (end-to-end, real subprocess calls, not mocked)

- [x] Directly exercised `run_ruff`, `run_semgrep`, `run_git_history`, and
  `aggregate_findings` against the real `sample_bad_repo` (real ruff/semgrep
  binaries via the activated `.venv`, real git history) — confirmed all three
  tools now report the identical `"app.py"` file path, and the git-history
  confidence boost applies correctly to the ruff finding.
- [x] Full CLI run via `review.py` also exercised the real graph with `aggregator`
  wired in (`graph_stub` writer log line updated to report aggregated-finding
  count) — worked end-to-end on an earlier run before the Gemini free-tier daily
  quota (20 req/day) was exhausted from repeated testing in this session; the
  quota exhaustion is an external constraint, not a code defect, and was
  confirmed to degrade gracefully (sub-agents' errors captured per-task, run
  completes with an empty-but-valid `aggregated_findings: []`, no crash).
- [x] Full test suite green: 37/37.

---

## Phase 5 — Fix Suggestion Agent ✅ DONE

Source: `/Users/abd/Downloads/fix-suggestion-agent.md` (verified byte-identical
to the `(1).md` duplicate). Adapted: aggregator output renamed `AggregatedFinding`
(collision avoidance with `Finding`).

**Deviation from the original text (documented at the top of Phase 4/5's tracker
entry earlier):** the plan originally called for extending `tools/tool_runner.py`
with a unified `"autofix"` capability. `tool_runner.py` was deleted in Phase 3.5
as dead code (nothing called it after the pivot to ReAct sub-agents calling tool
functions directly), so recreating a `ToolRunner` dispatch layer just for this one
capability would have reintroduced a layer with a single caller. Instead,
`fix_suggestion_agent_node` calls `autofix_tool.get_tool_autofix()` directly —
same "one entry per capability" spirit, just without the class wrapper.

Placement: strictly after aggregator, strictly before writer —
`aggregator → fix_suggestion_agent → writer_stub → END`. Never decides *whether*
something is a problem, only *how to fix* an already-confirmed finding.

Two fix sources, never blended silently: `tool_autofix` (deterministic — ruff
`--fix --diff` preview, or semgrep's `extra.fix` field; no LLM) vs `llm_suggested`
(single scoped Gemini call, windowed to ± 10 lines around the flagged line).
Both unavailable → `suggestion_source="none"`, finding still appears, never dropped.

- [x] `src/auditor/models/findings.py` (extended) — `FixSuggestion` (`finding_id`, `suggestion_source: Literal["tool_autofix","llm_suggested","none"]`, `diff_text`, `confidence`, `reason`)
- [x] `src/auditor/tools/autofix_tool.py` — `get_tool_autofix(finding, repo_path, timeout)`.
  Ruff path: `ruff check --fix --diff --select {rule_code} {file}` (confirmed
  empirically: `--diff` implies `--fix-only` and only prints the would-be patch
  to stdout — the file on disk is untouched). `--select` is scoped to the
  specific rule code pulled from `finding.raw_by_tool["ruff"]["code"]`, so the
  preview only shows a fix for *this* finding, not every fixable issue in the
  file. Semgrep path: `finding.raw_by_tool["semgrep"]["extra"]["fix"]` if
  present, no subprocess call. Both read-only; ruff tried first if a finding
  has both tools' findings merged onto it.
- [x] `src/auditor/tools/llm_fix_tool.py` — `suggest_fix_llm(finding, repo_path)`.
  Deviation from the original text: rather than having the LLM's
  `.with_structured_output(...)` target `FixSuggestion` directly, it targets a
  narrower internal `_LlmFixOutput` (`diff_text`, `confidence`, `reason` only) —
  `finding_id`/`suggestion_source` are always set by our own code afterward,
  never trusted from the model, so it can't mislabel its own output or
  reference the wrong finding. `_read_code_window()` reads flagged line ± 10,
  never the whole file. Same 1-retry-with-backoff wrapper as Day 2.
- [x] `src/auditor/prompts/nodes/fix_suggestion.xml` — minimal diff only, nothing
  outside window, decline (`diff_text=null` + `reason`) rather than guess.
- [x] `src/auditor/workers/fix_suggestion_agent.py` — `fix_suggestion_agent_node(state)`:
  try autofix → fall back to LLM → fall back to `"none"`, catches exceptions at
  every stage (autofix errors don't block the LLM fallback; LLM errors after
  retry degrade to `"none"` with the exception message as `reason`), logs a
  per-source count summary every run.
- [x] `src/auditor/state.py` — `fix_suggestions: list[dict]` added.
- [x] `src/auditor/graph.py` — `fix_suggestion_agent` inserted between
  `aggregator` and `writer_stub`.
- [x] `review.py` — CLI JSON output now includes `fix_suggestions`.
- [ ] `src/auditor/nodes/writer_node.py` — deferred to Phase 6 as originally
  planned (writer doesn't exist yet; `writer_stub` just logs a count for now).
- [x] `tests/test_autofix_tool.py` — ruff path with a real tmp-file write to
  assert the working tree is byte-identical before/after; ruff-rule-not-fixable
  and ruff-not-installed cases; semgrep with/without `extra.fix`; ruff-tried-
  before-semgrep ordering when a finding has both tools.
- [x] `tests/test_fix_suggestion_agent.py` — routing (autofix available →
  `tool_autofix`, only calls the LLM for findings without one), LLM fallback
  path, both-fail-cleanly path (no crash, `reason` populated), autofix
  exception still falls through to the LLM path, empty-findings case.

**11/11 new tests passing, 49/49 full suite.**

### Real bug found and fixed during end-to-end validation

Confirmed via `_ruff_autofix_diff`'s empirical test against real `ruff`: the
initial naive design (`ruff check --fix --diff {file}` with no `--select`)
would have previewed a fix for *every* fixable issue in the file, not just the
one flagged finding — wrong for a per-finding fix suggestion. Fixed by scoping
with `--select {rule_code}`, verified directly against the real `ruff` binary in
`examples/sample_bad_repo` that the scoped preview only touches the intended line
and the working tree stays byte-identical afterward.

### Verification (end-to-end, real subprocess calls where possible)

- [x] Directly exercised the full deterministic pipeline (`run_ruff` → `run_semgrep`
  → `run_git_history` → `aggregate_findings` → `fix_suggestion_agent_node`)
  against the real `sample_bad_repo`: the ruff F401 finding got a real
  `tool_autofix` diff matching ruff's own `--fix --diff` output; the semgrep
  `subprocess-shell-true` finding got its real `extra.fix` field
  (`"False"` — semgrep's literal suggested replacement for `shell=True`).
  Both resolved via `tool_autofix` — no LLM call needed for either finding in
  this fixture, which incidentally double-covers the "no Gemini key" case:
  confirmed the deterministic path alone produces a full, correct
  `fix_suggestions` list with zero API calls.
- [x] Confirmed via `git status`/`git diff` on `sample_bad_repo` after the run:
  the working tree was untouched — the autofix preview never wrote to disk.
- [x] Full test suite green: 49/49.
- [ ] The `llm_suggested` path (a real Gemini call producing a real diff) was
  **not** exercised end-to-end in this session — the free-tier Gemini quota
  (20 req/day) was exhausted during Phase 3.5/4 testing. It's covered by
  mocked unit tests (`test_fix_suggestion_agent.py`) but not a live call.
  Worth a follow-up real-key run once quota resets, specifically to check
  Gemini's response shape against `_LlmFixOutput` (the same content-block
  surprise that hit `TaskResult.content` in Phase 3.5 could in principle repeat
  here, though `.with_structured_output()` should shield this call from it the
  same way it already did for `orchestrator_node`).

### Exit criteria

- [x] Runs strictly after aggregator, never influences *whether* a finding exists
- [x] Two fix sources structurally distinct (`FixSuggestion.suggestion_source`);
  visual distinction in the report deferred to Phase 6 (writer doesn't exist yet)
- [x] No LLM call touches code outside the flagged window (`_read_code_window`
  hard-bounds the context; `_LlmFixOutput` doesn't let the model see or touch
  anything else)
- [x] No fix-generation failure ever crashes the pipeline or drops a finding
  (confirmed via `test_both_paths_failing_yields_none_without_crash`)
- [x] Autofix preview never mutates the working tree (confirmed both in a unit
  test with a real tmp-file write and in the real `sample_bad_repo` end-to-end run)

---

## Phase 6 — Writer node + full graph wiring ✅ DONE

- [x] `src/auditor/models/report.py` (new) — `FindingExplanation` (`finding_id`,
  `explanation`) and `WriterOutput` (`summary`, `explanations: list[FindingExplanation]`).
  Deliberately narrow: the LLM only ever produces prose, never structure.
- [x] `src/auditor/prompts/nodes/writer.xml` (new) — same XML injection-resistance
  convention as the other prompts; explicit rule that every `finding_id` must be
  copied verbatim from a finding's `id`, never invented.
- [x] `src/auditor/nodes/writer_node.py` — deterministic Python builds one markdown
  section per finding (file:line/message header, a metadata table of source
  tools + category, the explanation paragraph, then a "Suggested Fix" block).
  Findings are sorted worst-severity-first so the most important issues surface
  at the top of the report. Gemini (`.with_structured_output(WriterOutput)`,
  same 1-retry-with-backoff wrapper as Day 2) fills only the per-finding
  explanation text and the summary paragraph — never the table structure,
  ordering, or any finding's underlying data. On LLM failure, falls back to
  `_rule_based_writer_output` (templated summary sentence + each finding's own
  tool message as its "explanation"). Contract enforcement: if the LLM's
  response omits an explanation for some finding_id, a fallback explanation
  (the finding's own message) is patched in — no finding is ever left
  unnarrated in the final report.
- [x] Suggested-fix rendering (visually distinct per source, per the original
  spec): `tool_autofix` → "✓ deterministic fix" + fenced diff block;
  `llm_suggested` → "🤖 AI-suggested, review before applying" + fenced diff
  block; `none` → "no suggested fix" (+ the reason, if one was logged).
- [x] `src/auditor/state.py` — `report_markdown: str` added.
- [x] `src/auditor/graph.py` — `writer_stub` replaced with the real `writer`
  node: `synthesizer → aggregator → fix_suggestion_agent → writer → END`.
- [x] `review.py` — default output is now the rendered markdown report (matches
  the point of having a writer at all); added a `--json` flag to print the raw
  `aggregated_findings`/`fix_suggestions`/`git_history_signals` JSON instead,
  for debugging/scripting.
- [x] `--pr <number>` CLI flag — added via a new `src/auditor/github_integration.py`
  module (`resolve_pr_refs(github_repo, pr_number)`, PyGithub). Resolves to the
  PR's **base/head commit SHAs** (not branch names — SHAs are exact and don't
  require the branch to still exist locally), then hands off to the existing
  `get_diff(repo, base, head)` flow completely unchanged. `--github-repo`
  (owner/repo slug) is required alongside `--pr`; a new `github_token` setting
  (optional — unauthenticated calls work for public repos, just rate-limited
  harder) was added to `config/settings.py` and `.env.example`. `PyGithub>=2.0`
  added to `requirements.txt`.
- [x] `tests/test_writer_node.py` (new) — section rendering + fix-label
  wording, worst-severity-first sort order, LLM-failure fallback (templated
  summary + each finding's own message), omitted-explanation contract
  enforcement, empty-findings case. 4/4 passing.
- [x] `tests/test_github_integration.py` (new) — missing-`--github-repo` raises
  clearly, base/head SHA resolution via a mocked `Github` client, token-usage
  path (confirms `Github(token)` is called when `settings.github_token` is
  set). 3/3 passing.

**7/7 new tests passing (writer + github_integration), 56/56 full suite.**

### A real bug caught and fixed while writing `writer_node.py` (before it ever ran)

The first draft of `_rule_based_writer_output` and the contract-enforcement
patch in `writer_node.py` built `WriterOutput.explanations` by appending plain
`dict`s (e.g. `{"finding_id": f.id, "explanation": f.message}`) into a list
that elsewhere gets attribute-accessed as `e.finding_id`/`e.explanation` on the
assumption every element is a `FindingExplanation` object. Pydantic's
`model_copy(update=...)` does **not** validate/coerce its `update` values, so
mixing raw dicts into that list would have produced an `AttributeError` the
first time a fallback path fired (LLM failure, or an omitted finding_id) —
exactly the paths meant to be the *safety net*, so this would have broken
error handling at the moment it was needed most. Caught by re-reading the code
before running it, not by a test catching it after the fact; fixed by
constructing real `FindingExplanation(...)` instances in both places. Worth
remembering generally: `model_copy(update=...)` skips validation, unlike
constructing a model directly — don't rely on it to coerce raw dicts into
nested model fields.

### Verification (end-to-end, both the deterministic pipeline directly and the real CLI)

- [x] Ran the full real deterministic pipeline (`run_ruff` → `run_semgrep` →
  `run_git_history` → `aggregate_findings` → `fix_suggestion_agent_node` →
  `writer_node`) directly against `sample_bad_repo`, bypassing only the LLM
  layer (still exhausted from earlier phases' testing) — produced a complete,
  correctly-sorted (error before warning), correctly-labeled
  (`✓ deterministic fix` for both real findings, with real diff/replacement
  text) markdown report via the graceful-degradation fallback path.
- [x] Ran the real CLI (`review.py`) end-to-end against `sample_bad_repo` with
  the full graph (`orchestrator → run_batch → synthesizer → aggregator →
  fix_suggestion_agent → writer`) — confirmed the quota-exhaustion error
  propagates cleanly through every stage (orchestrator falls back to
  rule-based batch, all 3 sub-agents fail cleanly with the error captured,
  synthesizer/aggregator/fix-suggestion all produce empty-but-valid outputs,
  writer falls back to `_rule_based_writer_output`) and the CLI prints a
  clean `# Code Review Report\n\nNo findings.` — no crash anywhere in the
  7-node graph even under total LLM unavailability.
- [x] Confirmed the `--head`-or-`--pr`-required CLI validation raises a clear
  `typer.BadParameter` error when neither is given.
- [x] Full test suite green: 56/56.
- [ ] The `--pr` flag was **not** exercised against a real GitHub PR in this
  session (no GitHub remote/PR available for `sample_bad_repo`, a purely
  local fixture repo) — `resolve_pr_refs` is covered by mocked unit tests only.
  Worth a real run against an actual PR before treating this as fully proven.
- [ ] The writer's own LLM path (a real Gemini call filling real per-finding
  explanations) was likewise not exercised live this session — same exhausted
  free-tier quota noted in Phase 5. Covered by mocked tests only.

### Exit criteria

- [x] Deterministic Python owns the report's structure (sections, sort order,
  metadata table); the LLM only ever contributes prose (explanations, summary)
- [x] Two fix sources remain visually distinct in the rendered report
- [x] Full graph wired end-to-end: `orchestrator_node → run_batch_node →
  synthesizer_node → aggregator → fix_suggestion_agent → writer → END`
- [x] `--pr` implemented as a genuine alternative to `--base`/`--head`,
  resolving through the same `get_diff` path unchanged (not live-verified
  against a real PR, per above)
- [x] Full graph runs end-to-end against `sample_bad_repo`, including a
  worst-case total-LLM-outage run, without crashing at any node

---

## Phase 7 — README + demo ✅ DONE

- [x] **`README.md`** (new) — mermaid diagram of the full graph, a table mapping
  each stage to "LLM involved?", the tool-groundedness safeguard explained
  concretely (how `run_batch_node` extracts findings), the trade-off stated
  plainly (no-API-key detection limitation), repo layout tour, installation,
  configuration (shell env vars vs. local `credentials/.env`), full CLI usage
  with concrete examples, and a demo pointer.
- [x] **`examples/demo/README.md`** (new) — walkthrough of `sample_bad_repo`'s
  `feature` branch (the exact ruff F401 + semgrep `shell=True` issues + the
  git-history "recurring fix history" signal), with a **real, freshly captured**
  markdown report (not fabricated) embedded as the expected output, and a
  breakdown of what each part of that report demonstrates (severity sort order,
  the confidence boost from git history, both fixes being `tool_autofix`).

### Scope addition, not in the original plan text: CLI ergonomics + a real installability bug found while doing them

The user asked specifically how people would actually use this in a terminal
and to "ideate on that" — writing accurate CLI docs required first checking
whether the CLI, as it stood, was actually usable the way the README would
claim. It mostly wasn't:

- [x] **`--repo` now defaults to `.`** (current directory) instead of being
  required — matches the convention of `ruff`, `eslint`, `git` itself.
- [x] **`--head` now defaults to the currently checked-out branch** (new
  `auditor.tools.diff_tool.get_current_branch()`, via `git rev-parse
  --abbrev-ref HEAD`, `None` on detached HEAD or a non-git directory) — running
  `code-review-auditor` with zero arguments now reviews "what I'm currently
  working on vs. main," the same instinct as running `pytest`/`ruff check`
  with no arguments. Falls back to a clear `typer.BadParameter` if detection
  fails and `--pr` wasn't given either.
- [x] **`--output`/`-o` flag** added — writes the rendered report to a file
  in addition to stdout, for piping into CI artifacts or PR comments later.
- [x] **`[project.scripts]` entry point added to `pyproject.toml`**
  (`code-review-auditor = "auditor.cli:app"`) so `pip install -e .` registers
  a real console command usable from any directory, not just `python
  review.py` from inside this repo.

**A real bug found while verifying the entry point actually works once
installed:** `review.py` (the old sole entry point) sat at the repo root,
*outside* `src/` — it only ever worked because Python implicitly adds the
current working directory to `sys.path`, which was always true when running
`python review.py` from inside this repo, but is **not** true for an installed
console script invoked from an arbitrary directory. Confirmed by testing
`import review` from `/tmp`: `ModuleNotFoundError`. Fixed by moving the Typer
app itself into `src/auditor/cli.py` (part of the installed package); `review.py`
is now a two-line wrapper (`from auditor.cli import app`) kept only for
running straight from a clone without installing.

**A second, more significant bug found by the same check:** `config/settings.py`
— imported via `from config.settings import settings` in six different
`auditor` modules (`llm.py`, `logging_utils.py`, `github_integration.py`,
`run_batch_node.py`, `git_history_tool.py`, `fix_suggestion_agent.py`) — was
*also* a top-level package sitting outside `src/`, for the same reason niti-agents'
own `config/` folder is outside its `src/` (a pattern this project deliberately
mirrored back in Day 1). That mirror doesn't hold once this project's own goal
is "installable, usable-from-anywhere CLI tool," which niti-agents (a
long-running service, not a distributed CLI) never needed. Confirmed the same
way: `code-review-auditor --help`, run from `/tmp` against the installed
package, raised `ModuleNotFoundError: No module named 'config'`. Fixed by
moving the whole `Settings` class to `src/auditor/settings.py` (deleting the
top-level `config/` package entirely) and updating all six import sites. The
`env_file` path (a local-dev convenience pointing at `credentials/.env`) was
adjusted for the new file depth and reverified to still load real values
correctly - a missing/wrong `env_file` path was already confirmed (in Phase 6's
work) to silently no-op rather than error, so this was a "make local dev nicer"
fix, not a functional requirement; real shell environment variables were never
affected by this bug.

### Verification (end-to-end, all run for real)

- [x] `code-review-auditor --help`, run from `/tmp` (i.e. genuinely outside
  this repo, proving it's really installed) — now works correctly, listing all
  options, after both bugs above were fixed. Failed with `ModuleNotFoundError`
  before the fix, for both `review` and `config`.
- [x] `auditor.settings.settings` reverified to still load real values from
  `credentials/.env` after the file's relative path depth changed.
- [x] Ran the installed console command against `examples/sample_bad_repo`
  with no `--head` given — confirmed the log line `no --head given; using
  current branch 'feature'` and a correct diff detected, proving the
  auto-detect path works for real, not just in a unit test.
- [x] Full CLI run (installed command, real ruff/semgrep on `PATH`) still hit
  the same exhausted free-tier Gemini quota from earlier phases' testing —
  confirmed the same graceful degradation holds through the new CLI code path
  too (clean fallback at every stage, valid empty report, no crash).
- [x] `tests/test_diff_tool.py` — 3 new tests for `get_current_branch`
  (checked-out branch, detached HEAD → `None`, non-git directory → `None`).
- [x] Full test suite green: 63/63.

### Exit criteria

- [x] README accurately documents the actual CLI behavior (verified by
  running the documented commands for real, not just describing intent)
- [x] Demo doc's sample output is real, captured output, not fabricated
- [x] The package is genuinely pip-installable and usable as a terminal
  command from any directory - proven by testing from `/tmp`, not assumed

---

## Post-Phase-7 addition: selectable LLM provider (Gemini or Groq)

Not part of the original plan text — added after repeatedly hitting Gemini's
free-tier quota (20 requests/day) throughout Phases 3.5-7's testing, which
made live LLM-driven verification impossible for most of this project's
build. The user asked for a free alternative; Groq (console.groq.com) was
chosen — same LangChain-compatible interface (`.with_structured_output()`,
tool calling via `create_react_agent`), much higher free-tier rate limits,
and noticeably faster inference.

- [x] `src/auditor/llm.py` (rewrite) — `get_llm()` now branches on
  `settings.llm_provider` (`"gemini"` default, or `"groq"`), delegating to
  `_get_gemini_llm()`/`_get_groq_llm()`. Both provider SDKs are imported
  lazily inside their respective branch, not at module level, so installing
  only one provider's package doesn't break the other path. Every existing
  call site (`orchestrator_node`, `writer_node`, `llm_fix_tool`,
  `workers/factory.py`) required **zero changes** — they only ever called
  `get_llm()`/`get_llm(temperature=0.0)` and used the returned model generically,
  confirming the original single-function LLM access point paid off exactly
  as intended.
- [x] `src/auditor/settings.py` (extend) — `llm_provider: Literal["gemini","groq"]`,
  `groq_api_key`, `groq_model` (default `llama-3.3-70b-versatile`, a
  Groq-hosted model confirmed to support tool calling).
- [x] `requirements.txt`: `langchain-groq>=0.2`.
- [x] `credentials/.env.example` + `README.md`'s Configuration section updated
  to document `LLM_PROVIDER`/`GROQ_API_KEY`/`GROQ_MODEL`.
- [x] `tests/test_llm.py` (new) — provider selection (gemini vs. groq),
  missing-key errors for each provider (clear `RuntimeError` naming the right
  env var), model-override precedence. All mocked, no real API calls. 5/5 passing.

### Verification — the first genuinely live, full LLM-driven run this entire project

- [x] Minimal isolated call (`get_llm().invoke("Say OK")`) with a real Groq key
  succeeded immediately — first successful live LLM call in this session,
  after every Gemini attempt across Phases 3.5-7 hit the free-tier quota.
- [x] Full CLI run against `sample_bad_repo` (`LLM_PROVIDER=groq`,
  `llama-3.3-70b-versatile`) completed in **~7 seconds end-to-end** — orchestrator
  planned 3 tasks, all 3 ReAct sub-agents ran and found real results (1 ruff
  finding, 1 semgrep finding, 4 git-history signals), aggregator merged them
  into 2 findings, fix-suggestion agent resolved both via `tool_autofix`
  (no LLM fix call needed for either, same as prior deterministic-only runs),
  and — for the first time — **the writer produced genuine LLM-generated prose**
  instead of the templated fallback: a real summary paragraph and real
  per-finding explanations, while the underlying data (severity, confidence,
  fix labels) was identical to what the deterministic fallback path would have
  produced. This is direct proof of the writer's core design guarantee: the
  LLM only ever narrates, never decides structure or values.
- [x] Full test suite green: 68/68 (63 prior + 5 new `test_llm.py` tests).
- [x] `examples/demo/README.md` updated with this real Groq-sourced report
  (replacing the earlier deterministic-only capture) as the primary sample
  output, since it's a strictly better demonstration — a full live run, not a
  partial bypass of the LLM layer.

> **Note for future phases:** with a working free-tier key now available,
> Phase 8 (and any future live-verification work) should default to
> `LLM_PROVIDER=groq` rather than continuing to fight Gemini's 20/day cap.

---

## Phase 8 — GitHub Actions ✅ DONE (built last, per explicit ordering)

- [x] **`.github/workflows/review.yml`** — triggers on `pull_request`
  (`opened`/`synchronize`/`reopened`); `actions/checkout@v4` with
  `fetch-depth: 0` (full history — `get_diff`/`run_git_history` need real
  ancestry, not just the merge commit); installs Python deps + `pip install -e .`
  (registers the `code-review-auditor` console command, same as local dev,
  per Phase 7); `actions/setup-node` + best-effort `npm install -g eslint`
  (allowed to fail — the pipeline already degrades gracefully if eslint is
  missing, same as local); runs `code-review-auditor --repo . --base
  "${{ github.event.pull_request.base.sha }}" --head "${{
  github.event.pull_request.head.sha }}" --output review.md`; posts the
  report via `gh pr comment --body-file review.md` using the auto-provisioned
  `GITHUB_TOKEN`; uploads `run_logs/` as a build artifact (`if: always()`) —
  a small addition beyond the original plan text, since preserving the audit
  trail from every CI run directly reinforces the project's core pitch.
- [x] **Deliberate deviation from the plan text**: uses the PR event's own
  `base.sha`/`head.sha` directly rather than routing through the `--pr
  <number> --github-repo <slug>` CLI flag built in Phase 6. Both would work,
  but the workflow already has both SHAs for free from `github.event
  .pull_request` — going through `--pr` would mean a second, redundant
  GitHub API call (via `resolve_pr_refs`) just to re-derive information the
  workflow already has. `--pr` remains the right choice for **manual**
  invocation (reviewing a PR from your own terminal, where you don't have an
  Actions event payload to read SHAs from) — the CLI supports both, workflow
  and human each use whichever is actually convenient for them.
- [x] **Supports both LLM providers** (per the Post-Phase-7 addition above) —
  `LLM_PROVIDER` repo variable (defaults to `"gemini"`, matching the app's own
  default) selects between `GEMINI_API_KEY`/`GROQ_API_KEY` repo secrets.
  README's Configuration section recommends Groq for CI specifically, given
  Gemini's free-tier 20/day cap was hit repeatedly throughout this project's
  own development.
- [x] `requirements.txt`: `PyYAML>=6.0` added as a direct dependency (was
  already present transitively, but the new workflow test imports it directly).
- [x] `tests/test_github_actions_workflow.py` (new) — structural checks against
  the parsed YAML: valid syntax, correct trigger types, `pull-requests: write`
  permission present (required for `gh pr comment` to succeed), full-history
  checkout, PR-event SHAs used (not branch names), `GITHUB_TOKEN`-based
  comment posting, both provider env vars present. 7/7 passing.
- [x] `README.md`: new "Continuous integration" section explaining the
  workflow and how to enable it in a fork (which secret/variable to set).

### A real YAML gotcha caught while validating the workflow, before it ever reached GitHub

PyYAML (following YAML 1.1) parses a bare `on:` key as the **boolean `True`**,
not the string `"on"` — a well-known GitHub Actions footgun. GitHub's own
workflow parser special-cases `on` correctly regardless, so the workflow
would have run fine as originally written; but it would have silently broken
**this phase's own structural test** (`workflow["on"]` would raise `KeyError`
against a dict keyed by `True`) and any other YAML tooling run against the
file. Caught immediately by running the workflow through `yaml.safe_load()`
locally before writing the test — fixed by quoting the key (`"on":`).
`test_workflow_triggers_on_pull_request_events`'s docstring-style comment
documents why the quotes matter, so a future edit doesn't accidentally drop
them assuming they're just style.

### Verification — the one phase that couldn't be fully live-tested this session

This repo has **no git remote and no `gh` CLI available** in this environment
(confirmed via `git remote -v` and `which gh` before starting) — so, unlike
every other phase, there was no way to push this workflow to a real GitHub
repository and watch it actually fire on a real PR. Creating a real GitHub
repo and pushing to it would also be a visible, external action worth
confirming with the user first, not something to do silently mid-phase.

What **was** verified for real, to get as close as possible:

- [x] The workflow YAML parses correctly and has the expected structure
  (trigger, permissions, all 8 steps) — `tests/test_github_actions_workflow.py`, 7/7.
- [x] **The exact CLI invocation the workflow runs** —
  `code-review-auditor --repo . --base <sha> --head <sha> --output review.md`,
  using real commit SHAs (not branch names, matching exactly what
  `github.event.pull_request.base.sha`/`.head.sha` would provide) — was run
  for real against `sample_bad_repo`, with a live Groq call. Completed
  successfully end-to-end: real findings, real LLM prose, `review.md` written
  to disk with the exact content `gh pr comment --body-file review.md` would post.
- [x] Full test suite green: 75/75 (68 prior + 7 new).

**Not verified**: an actual GitHub Actions runner executing this file, a real
`gh pr comment` call succeeding against a real PR, and the `GITHUB_TOKEN`
auto-provisioning/permissions actually working as expected on a real repo.
These are standard, well-established patterns (this exact
checkout-then-diff-then-comment shape is common across PR-bot Actions), but
"well-established pattern" is not the same standard of proof this project has
held every other phase to — flagging that gap explicitly rather than quietly
lowering the bar for this one phase.

### Exit criteria

- [x] Workflow triggers on the right PR events, checks out full history
- [x] Reuses the exact same CLI/graph as local/manual runs - no CI-specific
  code path that could drift from what a human running this locally sees
- [x] Both LLM providers supported via repo variable/secrets
- [x] Audit trail (`run_logs/`) preserved as a CI artifact
- [ ] **Not met, explicitly**: a real GitHub Actions run actually succeeding
  end-to-end against a real PR. Revisit once this repo has a GitHub remote.

---

## Post-Phase-8 fix: `sample_bad_repo` was never actually reaching GitHub

The user pushed this repo to a real GitHub remote (`bharani2624/code-review-auditor`)
to start Phase 8's live testing. First check before touching anything: `git
log --all -- examples/sample_bad_repo` and `git show HEAD:examples/sample_bad_repo`
on the pushed commit showed the directory had **never actually been committed**
— `git status` only ever showed it as a single untracked directory (`??`),
never expanding to its individual files.

**Root cause:** `examples/sample_bad_repo/` had its own `.git` folder (it was
built in Day 1 as a real standalone git repo specifically so it could have
`main`/`feature` branches for the CLI's `--base`/`--head` diffing to work
against). A nested `.git` is a hard boundary for the parent repo — git treats
it like a submodule gitlink and silently skips its contents entirely unless
explicitly added as a submodule. This had been true since Day 1 and was
never caught, because every verification in Phases 1-8 ran the CLI locally
against the working-tree copy on disk, which was never affected — only
`git push` was.

**Fixed** (user chose "flatten to plain files" over "add as a submodule" or
"drop it from the pushed repo," when asked): `rm -rf examples/sample_bad_repo/.git`,
then rebuilt the demonstration history as a real linear sequence of commits
**in the main repo itself**, replacing the old nested `main`/`feature` branches:

- `demo-base` (tag) — clean `app.py`/`app.js`/`eslint.config.js`
- 4 subsequent commits reproducing the original nested repo's issue sequence
  (unused Python import, unused JS var, the `shell=True` subprocess call, and
  a second `fix:`-prefixed commit touching the same lines) — mirroring the
  original fixture's commit messages where it made sense to
- `demo-feature` (tag) — the final "bad" state

Using **tags** rather than branches was a deliberate choice: a persistent
`feature` branch in the main repo would look like unmerged work-in-progress
and could drift or conflict with real development; tags are inert pointers
that stay meaningful regardless of what `main` does afterward. All CLI/README
invocations changed from `--repo examples/sample_bad_repo --base main --head
feature` to `--repo . --base demo-base --head demo-feature`.

- [x] `.gitignore` extended: `examples/sample_bad_repo/package-lock.json`,
  `examples/sample_bad_repo/.ruff_cache/` (previously covered by the fixture's
  own now-deleted nested `.gitignore`).
- [x] `README.md` and `examples/demo/README.md` updated to the new invocation;
  the demo doc's sample report **re-captured fresh** against the flattened
  fixture (file paths in the report are now `examples/sample_bad_repo/app.py`
  instead of bare `app.py`, since the CLI runs from the outer repo root now).

### Verification

- [x] Ran `code-review-auditor --repo . --base demo-base --head demo-feature`
  for real, with a live Groq call — confirmed the same 2 findings (ruff F401,
  semgrep `subprocess-shell-true`), the same "recurring fix history" confidence
  boost (0.8, unchanged from before flattening — confirming the two `fix:`
  commits between the tags reproduce the original signal correctly), and both
  fixes still resolved via `tool_autofix`.
- [x] Full test suite green: 75/75 — confirmed unaffected, since
  `test_diff_tool.py`/`test_git_history_tool.py` use their own isolated
  `tmp_path` git fixtures via `conftest.py`, never `examples/sample_bad_repo`
  itself.

---

## Reference files (read for pattern, don't copy verbatim)

- `/Users/abd/niti-agents/src/hybrid_rca/core/query_executor.py` — `ToolRunner` dispatch shape
- `/Users/abd/niti-agents/src/agents/orchestration/graph.py` — `_route_after_*`, conditional edges
- `/Users/abd/niti-agents/src/agents/orchestration/nodes/rca_why_reasoner_node.py`, `rca_confidence_scorer_node.py` — structured output + `model_copy` runtime enforcement, fallback-on-failure shape
- `/Users/abd/niti-agents/config/settings.py`, `/Users/abd/niti-agents/src/services/logging_service.py` — settings/logger conventions
- `/Users/abd/niti-agents/src/agents/prompts/loader.py` — one-function-per-scope prompt loader, `__TOKEN__`/`.replace()` convention
- `/Users/abd/niti-agents/src/utils/llm.py` — `get_llm()` shape (tenant/Vertex branching not reusable; only the `ChatGoogleGenerativeAI(...)` construction is)
- `/Users/abd/niti-agents/src/utils/retry.py` — unused dead-code retry helper; shape only, not mirrored 1:1
- `/Users/abd/causal-engine` — flat standalone-repo package layout
- `/Users/abd/Downloads/fix-suggestion-agent.md` — original Fix Suggestion Agent addendum (confirmed byte-identical to `fix-suggestion-agent (1).md`)
- `docs/subagent-architecture.md` — full standalone design doc for Phase 3.5
