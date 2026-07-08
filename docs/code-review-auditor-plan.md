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
| 7 | README + demo | ⏳ not started |
| 8 | GitHub Actions | ⏳ not started |

**Next concrete action:** Phase 7 — README (mermaid diagram, pitch, setup) + a demo script/doc under `examples/demo/` using a real public repo.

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
- [x] **`src/auditor/workers/factory.py`** — `get_worker_graph(sub_agent_id, repo_path, timeout)`. Takes `repo_path`/`timeout` as explicit params (not a module-level contextvar) since each CLI run has its own repo/timeouts — simpler and more testable than global state.
- [x] **`src/auditor/tools/worker_tools.py`** — `WORKER_TOOL_BUILDERS: dict[str, Callable]` mapping each sub-agent id to a **builder function** (`build_static_analysis_tool(repo_path, timeout) -> BaseTool`), not a list of pre-built tool objects — each CLI run needs tools bound to that run's specific repo_path/timeout, so tools are constructed fresh per run rather than as module-level singletons.
- [x] **`@tool`-decorated builders**, thin wrappers around the *existing, unchanged* deterministic functions, each returning a **JSON string** (not a dict) so `run_batch_node` controls deserialization exactly rather than depending on LangChain's default stringification of a dict return value:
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

## Phase 7 — README + demo ⏳ not started

- [ ] README: mermaid diagram, "why tool-grounded + audit trail" pitch, setup, sample-repo instructions
- [ ] Demo script/doc using a real public repo with a known issue under `examples/demo/`

---

## Phase 8 — GitHub Actions ⏳ not started (built last, per explicit ordering)

- [ ] `.github/workflows/review.yml` — trigger on `pull_request`, `fetch-depth: 0`,
  install ruff/eslint/semgrep, run CLI against PR head/base SHAs, post result as PR
  comment via `GITHUB_TOKEN`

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
