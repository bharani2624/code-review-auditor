# Code Review Auditor

A multi-agent code review & security auditor that reviews a git diff (or a
GitHub PR) by dispatching to specialist agents — each one grounded in a real,
subprocess-run tool (ruff, eslint, semgrep, `git log`) — and produces a
markdown report with cross-tool-deduped findings, confidence scores, and
suggested fixes.

## Why this exists

Most AI code review tools (Gemini Code Assist, Copilot's PR reviews, etc.) are
a single model reading your diff and telling you what it thinks is wrong.
That's fast, but it's a black box: you can't tell whether a finding came from
real static analysis or from the model pattern-matching on vibes, and there's
no audit trail to point at when someone asks "why did it flag this?"

This project takes the opposite bet: **every finding must be traceable to a
real tool's output.** An LLM orchestrates *which* tools run and narrates the
results in plain English, but it never gets to invent a finding that a tool
didn't actually produce. Concretely:

- Every `Finding` carries the tool's raw output in a `raw` field — you can
  always see the actual `ruff`/`eslint`/`semgrep` JSON that produced it.
- Sub-agents are real ReAct agents that call real tools; their findings are
  extracted from the tool's `ToolMessage` payload, **never** from the agent's
  own prose summary (see [Architecture](#architecture) below).
- Fix suggestions are labeled by source: a deterministic tool patch
  (`✓ deterministic fix`, e.g. `ruff --fix --diff`) is never confused with an
  LLM-generated one (`🤖 AI-suggested, review before applying`).
- Every run writes a JSONL audit log (`run_logs/run_<timestamp>.jsonl`) — every
  tool invocation, every LLM call, every fallback decision, in order.

The LLM's job is orchestration and narration. The tools' job is finding real
issues. Those two responsibilities are never blended.

## Architecture

```mermaid
graph TD
    A[orchestrator] -->|has tasks| B[run_batch]
    A -->|no tasks| E[synthesizer]
    B -->|done| E
    B -.->|not done, not expected in practice| A
    E --> F[aggregator]
    F --> G[fix_suggestion_agent]
    G --> H[writer]

    B -.-> S1[static_analysis sub-agent]
    B -.-> S2[security_scan sub-agent]
    B -.-> S3[git_history sub-agent]
```

| Stage | What it does | LLM involved? |
|---|---|---|
| **orchestrator** | Given the diff's changed files, decides which sub-agents apply (static analysis, security scan, git history) and writes each one a task | Yes — Gemini, with a deterministic rule-based fallback if the call fails |
| **run_batch** | Executes each sub-agent as a real **ReAct agent** (its own system prompt, bound to exactly one tool) in parallel; extracts findings strictly from `ToolMessage` payloads | Yes — each sub-agent is Gemini + one tool |
| **synthesizer** | Mechanically routes each sub-agent's findings into typed state (`static_findings`, `security_findings`, `git_history_signals`) | No — pure Python |
| **aggregator** | Deduplicates findings that land on the same file/line across tools, computes a confidence score (boosted by git-history risk signals) | No — pure Python |
| **fix_suggestion_agent** | For each finding, tries a deterministic tool autofix first (`ruff --fix --diff`, semgrep's `extra.fix`); only falls back to a scoped Gemini call if no deterministic fix exists | Only as a fallback |
| **writer** | Builds the markdown report — table structure, sorting, and fix labels are all deterministic Python; Gemini only fills in per-finding explanations and the summary paragraph | Yes, for prose only — never for structure |

**The tool-groundedness safeguard**, concretely: `run_batch_node` walks every
sub-agent's message history and only pulls `tool_findings` out of
`ToolMessage` entries (the tool's actual JSON return value). A sub-agent's
final natural-language summary is kept as free-text narration but is never a
source of findings — even if the model's prose claims something the tool
didn't report, it can't reach the final output. This is enforced in code, not
just by convention (see `tests/test_run_batch_node.py`'s adversarial test).

**Trade-off, stated plainly:** because sub-agents are LLM-driven ReAct agents
(not direct Python calls to the tools), running any sub-agent requires a
working Gemini API key. Without one, the orchestrator falls back to a
deterministic task plan, but the sub-agents themselves still can't run — the
pipeline degrades gracefully (empty findings, no crash) rather than silently
lying about what it checked.

### Why Plan-and-Execute *and* ReAct, not one or the other

This is a deliberate hybrid, not an either/or choice:

- **orchestrator → run_batch is Plan-and-Execute.** One LLM call decomposes
  the diff into a typed `Batch` (which sub-agents run, what task each gets,
  parallel vs. sequential), and `run_batch_node` mechanically executes that
  plan — no re-planning loop.
- **Each sub-agent is ReAct.** Inside its own execution, a sub-agent reasons
  about calling its one tool, observes the result, and narrates — a bounded
  reason → act → observe loop.

This split is the right fit specifically at the *orchestration* layer,
for three reasons:

1. **Parallelism.** A single continuous ReAct loop deciding "which sub-agent
   next" is inherently sequential. An explicit `Batch` with
   `execution: "parallel"` is what lets `run_batch_node` actually fan out all
   3 sub-agents on real threads — that's lost if planning and execution share
   one loop.
2. **Auditability.** A typed, logged "here's what I decided to run and why"
   step, separate from "here's what happened when I ran it," is what makes
   the JSONL audit trail legible. Blend planning into one continuous ReAct
   trace and "we decided wrong" vs. "the tool call failed" become hard to
   tell apart.
3. **The decomposition is static, not discovery-dependent.** The orchestrator
   doesn't need intermediate results to decide "run static analysis on these
   files" — it's fully decomposable from the diff alone. That's the textbook
   condition for Plan-and-Execute; when the next step genuinely depends on
   what a previous one returns, that's where ReAct's tighter loop earns its
   keep instead.

**An honest limitation of the current design:** the ReAct layer at the
sub-agent level is somewhat underexploited *today*. Each sub-agent has
exactly one tool and, in practice, makes exactly one call to it — there's
very little actual multi-step reasoning happening, so each sub-agent call
pays for an extra LLM round-trip (latency, cost, a place for the model to
skip the tool call or hallucinate) for what's currently a near-deterministic
single invocation. ReAct earns its cost when a sub-agent has to decide
*between* tools, retry with adjusted arguments, or make a follow-up call
based on what it observed — none of which happens here yet. If no sub-agent
is ever given a second tool or adaptive retry logic, collapsing that layer to
a plain (non-agentic) LLM call would be a reasonable simplification. It's
built as ReAct today because it mirrors a proven orchestrator/ReAct-worker
pattern and leaves room for that future (e.g. a `security_scan` sub-agent
that gains a second tool like `bandit` alongside `semgrep`, and needs to
choose between them).

### Repo layout

```
code-review-auditor/
├── review.py                    # thin wrapper: `python review.py` if you haven't installed the package
├── src/auditor/
│   ├── cli.py                   # the actual Typer CLI (installed as `code-review-auditor`)
│   ├── graph.py                 # LangGraph wiring — the table above, as code
│   ├── state.py                 # AuditState TypedDict — the graph's shared state shape
│   ├── settings.py              # Settings (pydantic-settings) — env vars / credentials/.env
│   ├── context.py               # ContextVars for repo_path/timeout (see "Tools are LLM-callable" below)
│   ├── nodes/                   # orchestrator, run_batch, synthesizer, aggregator, writer
│   ├── workers/                 # ReAct sub-agent factory + fix-suggestion agent
│   ├── tools/                   # ruff/eslint/semgrep/git-history subprocess wrappers + @tool-decorated versions
│   ├── models/                  # Pydantic contracts (Finding, AggregatedFinding, FixSuggestion, ...)
│   └── prompts/                 # external .xml prompt files (nodes/ and workers/)
├── examples/sample_bad_repo/    # a tiny fixture repo with real, intentional issues (see Demo below)
└── tests/
```

### Tools are LLM-callable, but never LLM-configured

Each tool (`static_analysis_tool`, `security_scan_tool`, `git_history_tool`) is
a plain function decorated with `@tool` at module level — the LLM can call it,
see its docstring, and pass it arguments like `file_paths`. But `repo_path` and
the subprocess `timeout` are **never** something the model supplies: they're
read internally from `src/auditor/context.py`, a small `ContextVar`-based
module set once per sub-agent run (mirroring the same pattern used for
multi-tenant context in the author's other agent projects). This keeps the
LLM's surface area to exactly what it should control — *which files* to check
— while the *how* (what repo, what timeout) stays outside its reach.

## Installation

```bash
git clone <this-repo> && cd code-review-auditor
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

This registers a `code-review-auditor` console command (via
`[project.scripts]` in `pyproject.toml`), so it works as a real terminal tool
from **any directory**, not just from inside this repo:

```bash
cd ~/some-other-project
code-review-auditor --base main --head my-feature-branch
```

If you'd rather not install it, `python review.py ...` works identically from
inside this repo's directory.

You'll also want the underlying tools on your `PATH` for real findings (all
optional — each degrades gracefully if missing):

```bash
pip install ruff semgrep   # already installed if you followed the steps above
npm install -g eslint      # or a local node_modules with eslint, for JS/TS
```

## Configuration

The LLM backend is selectable — `get_llm()` is the single place every node
and sub-agent gets its model from, and it branches on `LLM_PROVIDER`. Two
providers are wired in today: **Gemini** (default) and **Groq** (free tier,
much higher rate limits, and noticeably faster — a full review of
`sample_bad_repo` completes in ~7 seconds on Groq's `llama-3.3-70b-versatile`
vs. repeatedly hitting Gemini's free-tier 20-requests/day cap in testing).

Copy `credentials/.env.example` to `credentials/.env` and fill in:

```bash
LLM_PROVIDER=gemini   # or "groq"

GEMINI_API_KEY=       # from aistudio.google.com/app/api-keys
GEMINI_MODEL=gemini-2.5-flash
GROQ_API_KEY=         # from console.groq.com -> API Keys
GROQ_MODEL=llama-3.3-70b-versatile

GITHUB_TOKEN=         # optional - only needed for --pr against private repos or to avoid GitHub's low unauthenticated rate limit
```

You only need the key for whichever provider you've selected — `get_llm()`
raises a clear `RuntimeError` naming the missing env var if you haven't set
the right one.

If you've installed this package and are running it against some other
project (not a clone of this repo), `credentials/.env` won't exist next to
the installed package — that's fine, it's a local-dev convenience only.
**Real shell environment variables always work regardless:**

```bash
export LLM_PROVIDER=groq
export GROQ_API_KEY=...
code-review-auditor --base main --head my-branch
```

**No API key?** The tool-based findings (ruff/eslint/semgrep/git-history) all
require a working LLM call today, since sub-agents are ReAct agents (see the
trade-off note in [Architecture](#architecture)). Without one, the run still
completes cleanly and produces a valid (empty) report rather than crashing —
useful to confirm the pipeline is wired correctly, but not useful for an
actual review.

## CLI usage

```
code-review-auditor [OPTIONS]

  --repo TEXT          Path to the local git repo to review (default: current directory)
  --base TEXT          Base git ref (default: "main")
  --head TEXT          Head git ref (default: your currently checked-out branch)
  --pr INTEGER         GitHub PR number - resolves base/head via the GitHub API
  --github-repo TEXT   owner/repo slug, required alongside --pr
  --json               Print raw findings/suggestions JSON instead of the markdown report
  --output, -o TEXT    Also write the report to this file
```

**The common case — reviewing what you're currently working on:**

```bash
cd my-project
code-review-auditor
```

With no flags at all, this reviews your current branch against `main` right
from wherever you happen to be — the same instinct as running `pytest` or
`ruff check` with no arguments.

**Reviewing a specific branch or a repo you're not currently in:**

```bash
code-review-auditor --repo ~/code/other-project --base develop --head feature/new-thing
```

**Reviewing a GitHub PR directly (resolves base/head via the GitHub API,
using the PR's exact commit SHAs so it works even if the branches have moved):**

```bash
code-review-auditor --pr 42 --github-repo yourname/yourrepo
```

**Piping into other tools or CI:**

```bash
code-review-auditor --json > findings.json
code-review-auditor --output review.md   # writes the report to a file, still prints to stdout too
```

## Demo

`examples/sample_bad_repo/` is a tiny fixture with real, intentional issues,
committed directly into this repo's own history (between the `demo-base` and
`demo-feature` tags) so you can see the whole pipeline run against something
concrete without needing a real external project:

```bash
code-review-auditor --repo . --base demo-base --head demo-feature
```

See `examples/demo/README.md` for a walkthrough of exactly what it finds and
why, plus a real captured sample of the report.

## Continuous integration

`.github/workflows/review.yml` runs this tool against every pull request and
posts the report as a PR comment — same CLI, same graph, just triggered by
GitHub instead of your terminal. It uses the PR's exact base/head commit SHAs
from the event payload (not `--pr`/`--github-repo`, since the workflow
already has both SHAs without another API round-trip).

To enable it in your own fork/repo: add a `GEMINI_API_KEY` or `GROQ_API_KEY`
repository secret (matching whichever `LLM_PROVIDER` repo variable you set —
defaults to `gemini`), and the workflow picks it up automatically on the next
PR.

## Development

```bash
pytest                 # full test suite
ruff check src tests   # lint the auditor's own code
```

`docs/code-review-auditor-plan.md` is the full phase-by-phase build log —
every design decision, every real bug found during end-to-end validation, and
what's left. `docs/subagent-architecture.md` is a deeper dive on the
orchestrator/ReAct sub-agent design specifically.
