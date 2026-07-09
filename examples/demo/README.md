# Demo: reviewing `sample_bad_repo`

`examples/sample_bad_repo/` is a tiny fixture with real, intentional issues,
committed directly into this repo's own git history — between the
`demo-base` and `demo-feature` tags — so you can see the full pipeline run
against something concrete without needing to find or clone an external
"real" repo.

(Earlier versions of this fixture lived in a separate nested git repo. That
meant its contents were silently skipped whenever this project was pushed —
nested `.git` directories aren't tracked by the parent repo. It's now flat,
plain files, committed like everything else.)

## What's in the diff between `demo-base` and `demo-feature`

`app.py`:

```python
import os
import subprocess


def add(a, b):
    return a + b


def run_command(cmd):
    # NOTE: shell=True is intentionally left in place for this demo fixture -
    # it's the finding semgrep is supposed to catch.
    subprocess.run(cmd, shell=True)
```

Two real, tool-detectable issues:
1. **`import os` is never used** — a real `ruff` `F401` violation.
2. **`subprocess.run(cmd, shell=True)`** — a real `semgrep` finding
   (`python.lang.security.audit.subprocess-shell-true...`), flagging a
   command-injection risk if `cmd` ever contains untrusted input.

`app.js` also has an intentional `eslint` `no-unused-vars` violation, and the
commit history on `app.py` between the two tags includes two `fix:`-prefixed
commits touching the same lines — enough for the git-history sub-agent to
flag it as **"recurring fix history"**, which boosts that finding's
confidence score in the final report.

## Running it

```bash
# from the repo root, after `pip install -e .` (see README.md)
code-review-auditor --repo . --base demo-base --head demo-feature
```

This needs `ruff` and `semgrep` on `PATH` (installed via `requirements.txt`)
and a working LLM key for whichever `LLM_PROVIDER` you've configured (see the
main README's Configuration section) — every sub-agent is an LLM-driven ReAct
agent, so without a key the run will still complete but won't find anything
(see the "no API key" note in the main README). **Groq's free tier is a good
choice for trying this demo** — it's fast enough that the full run below took
about 11 seconds end-to-end.

## What a real run finds

Below is real, captured output from a genuine full pipeline run — orchestrator
→ 3 parallel ReAct sub-agents (real `ruff`/`semgrep`/`git log` calls) →
synthesizer → aggregator → fix-suggestion agent → writer — against this exact
fixture, using `LLM_PROVIDER=groq` with `llama-3.3-70b-versatile`:

````markdown
# Code Review Report

There are two findings in this diff, one of which is a security error with high confidence. The security error is due to the use of `shell=True` in the `subprocess.run` function, which can allow an attacker to execute arbitrary commands. The other finding is a warning about an unused import, which can make the code harder to read and understand. Overall, it is recommended to address the security error and remove the unused import to improve the security and readability of the code.

---

### examples/sample_bad_repo/app.py:12 — Found 'subprocess' function 'run' with 'shell=True'. This is dangerous because this call will spawn the command using a shell process. Doing so propagates current shell settings and variables, which makes it much easier for a malicious actor to execute commands. Use 'shell=False' instead. (error, confidence 0.9)

| Field | Value |
| --- | --- |
| Source tool(s) | semgrep |
| Category | security |

The use of `shell=True` in the `subprocess.run` function is a security risk because it can allow an attacker to execute arbitrary commands. It is recommended to use `shell=False` instead to prevent this vulnerability.

**Suggested Fix:** ✓ deterministic fix
```diff
False
```

### examples/sample_bad_repo/app.py:1 — `os` imported but unused (warning, confidence 0.8)

| Field | Value |
| --- | --- |
| Source tool(s) | ruff |
| Category | style |

The `os` module is imported but not used in the code, which can make the code harder to read and understand. It is a good practice to remove unused imports to keep the code clean and organized.

**Suggested Fix:** ✓ deterministic fix
```diff
--- examples/sample_bad_repo/app.py
+++ examples/sample_bad_repo/app.py
@@ -1,4 +1,3 @@
-import os
 import subprocess


Would fix 1 error.
```
````

Notice a few things this demonstrates directly:

- **The summary paragraph and per-finding explanations are real LLM prose**
  this time (compare to a no-API-key run, where these would instead be
  templated: `"N finding(s) across N file(s). Worst severity: X."` and each
  finding's own raw tool message verbatim) — but the *data* (file, line,
  severity, confidence, source tools) is identical either way, because the
  writer only ever lets the LLM narrate, never decide.
- **Findings are sorted worst-severity-first** — the security finding (error)
  appears before the style finding (warning), regardless of which sub-agent
  found it first or file order.
- **Confidence reflects real signal, not a guess.** The `os` import finding's
  confidence is `0.8`, not the ruff-alone base of `0.5` — the git-history
  sub-agent's "recurring fix history" signal for `app.py` boosted it, because
  this file was touched by two `fix:`-prefixed commits between `demo-base`
  and `demo-feature`.
- **Both fixes are `✓ deterministic fix`** — no LLM was involved in generating
  either suggested patch, even though this was a fully live LLM-driven run.
  The ruff fix is literally `ruff`'s own `--fix --diff` preview; the semgrep
  "fix" (`False`) is semgrep's own suggested replacement for `shell=True`,
  read straight out of its scan JSON. If you introduce an issue neither tool
  can auto-fix, you'd instead see `🤖 AI-suggested, review before applying`
  with an LLM-generated diff — visually distinct, so you always know which
  kind of suggestion you're looking at.
- **Nothing here came from an LLM inventing an issue.** Every line in the
  table above traces back to a real `ruff`/`semgrep`/`git log` invocation —
  you can find the exact raw tool JSON in `run_logs/run_<timestamp>.jsonl`
  after any real run.

## Trying it against your own repo

Point `--repo`/`--base`/`--head` at any local git repo instead:

```bash
cd ~/some/other/project
code-review-auditor --base main --head my-branch
```

Or review a GitHub PR directly:

```bash
code-review-auditor --pr 42 --github-repo yourname/yourrepo
```
