# RepoFix — AI Code Investigation Agent

Investigate Python repositories with source citations, proposed fixes, and local Docker verification.

## Live demo

**[Try RepoFix in your browser](https://repofix-issue-lab.timelesssalmon8192.chatgpt.site)**

The hosted browser demo supports public GitHub repositories and uses your own OpenRouter API key for live investigations. Bundled examples are available without a key. Generated findings and implementation plans are suggestions to review; they are not automatically verified fixes. Docker test execution is available locally.

This repository contains the Python application. The linked demo uses a separate browser implementation of the investigation workflow, so its interface and available features can differ.

---

# OpenRouter edition — quick start

Extract into a NEW folder. Run `start.bat` on Windows or `bash start.sh` on macOS/Linux once to create `.env`. Stop the server, edit `.env`, and set:

```dotenv
OPENROUTER_API_KEY=your_key_here
OPENROUTER_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
REPOFIX_MAX_TOKENS=4000
```

Restart the launcher. Open http://localhost:3000 and select **OpenRouter · Nemotron free**. Keep your key private. Do not copy the old `.env` over this file; enter the new key locally. Stop the old app first to free port 3000.

This edition uses the model ID and API endpoint you supplied. It omits the unsupported `response_format` parameter, requests JSON through the existing schema prompt, and validates the returned actions locally. It excludes provider reasoning fields from output. Free models can still have quota, availability, and account restrictions. No paid fallback is configured; model IDs must end in `:free`.

Billing/authentication errors now stop immediately and show the provider message, rather than consuming the agent's step budget with retries. Rate limits and server failures retain bounded retries. Live OpenRouter access has not been tested because no key was supplied. Tests use mocked API responses.

CLI example: `repofix run --repo examples/shop --issue "Discount total is wrong" --mode openrouter`.
Evaluation: `repofix eval --mode openrouter --verify --output artifacts/agent-evaluation.json`.

The original documentation below describes the optional Mistral mode and shared architecture; use OpenRouter mode and the variables above for this edition.

---

# RepoFix

An evidence-grounded issue investigation agent using Mistral. Run locally, inspect a Python repository, generate a cited diagnosis and proposed patch, and verify a reproduction test inside Docker.

**Two explicit modes:** Offline demo uses scripted answers for the three included shop bugs. Mistral mode makes real API calls and supports your local repositories. Offline success is not evidence of model accuracy.

## Start in two minutes

Requires **Python 3.10+** and internet for the initial dependency installation. Python 3.12 is recommended.

1. Extract the ZIP and open a terminal in the `repofix` folder.
2. On macOS/Linux: `bash start.sh`. On Windows: double-click `start.bat` or run it in a terminal.
3. Open **http://127.0.0.1:3000**. Choose a sample issue and click **Investigate issue**.

The launcher creates `.venv`, installs dependencies using `requirements.lock.txt`, and copies `.env.example` to `.env` if needed. Subsequent launches reuse the environment. Stop the server with Ctrl+C.

## Enable your Mistral free API

Edit `.env` in the project folder:

```dotenv
MISTRAL_API_KEY=your_actual_key
MISTRAL_MODEL=mistral-small-latest
REPOFIX_REPOS=./examples
```

Restart the app and select **Mistral API · live model**. Select a JSON-output-capable model available in your own Mistral account. The example model name is configurable; free access, quotas, and model availability are controlled by Mistral and are not guaranteed by this app. Do not paste your API key into an issue or commit `.env`.

The adapter uses Mistral's HTTPS chat-completions API directly through HTTPX. It provides schema-validated JSON actions, bounded retries for HTTP 429/5xx and connection errors, response caching, token accounting, and configurable output/step limits. No paid vector database, embedding service, or orchestration service is needed. Cache hits spend no new API tokens; token counts report actual new usage, not cached logical usage. Billing cost is not estimated because free-tier terms and account pricing vary.

## Verify the fix

Install and start Docker Desktop (Windows/macOS) or Docker Engine (Linux). Build the image once from the project folder:

```sh
docker build -f Dockerfile.sandbox -t repofix-sandbox:1 .
```

In the app, open **Verification** and click **Run isolated verification**. RepoFix copies the filtered source snapshot into a temporary directory, runs the generated unittest on the original code, applies the exact proposed replacements to the copy, reruns the same test, and runs unittest discovery. Original files remain untouched.

Execution uses a non-root container with no network, read-only source/root filesystem, dropped capabilities, CPU/memory/process limits, and a 35-second timeout per command. Docker is required only for execution; investigation and exports work without it. Use a local Docker daemon sharing the machine's filesystem. A remote Docker daemon cannot mount these local temporary directories. Docker provides process isolation, not a guarantee against all hostile code.

The default image supports Python standard-library projects. Add pinned project dependencies to `Dockerfile.sandbox` and rebuild for other repositories. Verification does not run arbitrary project shell commands. Projects requiring pytest, external services, build steps, or files excluded by indexing need an adapted runner. A reproduction that goes from fail to pass is useful evidence, not a proof of correctness. Generated tests can be weak or misleading; review them.

## Investigate your own repository

Clone a repository yourself into a parent directory, e.g. `my-repos/project-name`, then set:

```dotenv
REPOFIX_REPOS=./my-repos
```

Restart RepoFix and select `project-name`. Paste a GitHub issue's title, description, and relevant stack trace into the issue box. The app does not fetch GitHub issue URLs or clone repositories automatically. It reads local code and never needs a GitHub token for investigation.

Mistral receives the issue, a bounded file index, and retrieved code snippets. Only share code you are permitted to send. Indexing skips hidden paths, common credential filenames, symlinks, binaries, and build/dependency directories. This is a convenience filter, not a comprehensive secret detector. Reads and edits are constrained to the indexed repository. Scope large monorepositories to a smaller source tree: at most 600 files and 120 KB per file are indexed. Treat the web app as a local single-user tool; it binds to localhost and has no multi-user authentication.

## Architecture and technique

```mermaid
flowchart LR
    A[Issue + local repository] --> B[Line-addressed chunks]
    B --> C[BM25 retrieval]
    C --> D[Mistral JSON action loop]
    D -->|search or read| C
    D --> E[Validate citations and exact edits]
    E --> F[Review diagnosis, patch, test, traces]
    F --> G[Docker: before / after / regression]
    F --> H[Download PR review bundle]
    G --> H
    D --> I[(SQLite traces and response cache)]
```

The technique is **retrieval-augmented tool use with deterministic validation**. BM25 ranks overlapping source chunks without an embedding API. A bounded controller exposes only search, read, and finish actions, expressed as validated JSON rather than provider-specific native function calls. Mistral can refine retrieval before proposing a fix. Pydantic validates shape; the application verifies citation ranges were actually observed, edit targets were read, old substrings match exactly once, and generated tests parse as Python. Invalid responses receive bounded correction feedback. The model has no shell, filesystem-write, or publishing tool.

The trace records external tool actions, evidence, validation errors, and final findings. It does not request hidden model reasoning. Self-reported confidence is qualitative and uncalibrated. Syntax/range validation does not establish semantic truth. Prompt instructions identify source text as untrusted; enforcement depends on the constrained tool surface and validation, not on the prompt alone.

Files: `agent.py` controls investigation; `retrieval.py` implements BM25; `provider.py` adapts Mistral; `sandbox.py` executes tests; `store.py` persists results; `app.py` exposes FastAPI; `static/` contains the dependency-free web UI.

## Evaluate and compare

Activate the environment (`source .venv/bin/activate` or `.venv\Scripts\activate` on Windows):

```sh
python -m pytest -q
repofix eval --mode demo --verify --output artifacts/demo-evaluation.json
repofix eval --mode mistral --verify --output artifacts/agent-evaluation.json
repofix eval --mode mistral --baseline --verify --output artifacts/baseline-evaluation.json
```

The **Evaluation** button in the UI displays these saved reports. The baseline uses the same initial BM25 evidence with one model call; it cannot refine retrieval. This isolates the benefit of the action loop, rather than changing retrieval and model at the same time.

Reports include completion rate, cited-file precision/recall, fail-to-pass verification rate, latency, token usage, and per-case failures. Verification failures remain in the denominator. `verified_fix_rate` is null when execution was not requested. File recall measures whether expected files were cited, not whether the explanation is correct. Cached runs have different latency/token behavior; clear `data/repofix.sqlite` before a cold benchmark (this also deletes local history), or report cache hits alongside results.

The bundled three cases are **synthetic smoke tests visible during development**, not a real held-out benchmark. To make a credible resume claim, create a separate JSONL dataset with 20–30 real issues from projects whose licenses permit use. Check out each repository at the commit before its fix; record the issue URL, base commit, and expected files. Keep future fix code and hidden tests out of the agent's checkout. Do not tune prompts on held-out cases. Match model version, budgets, and repository snapshots across agent and baseline runs. Review diagnosis correctness manually and run independent existing/hidden tests when possible.

Example dataset row (extra metadata fields are preserved in your source dataset):

```json
{"id":"project-issue-123","repo":"my-repos/project-before-fix","issue":"Full issue text…","expected_files":["src/module.py"],"issue_url":"https://github.com/OWNER/REPO/issues/123","base_commit":"REPLACE_WITH_REAL_COMMIT"}
```

Run with `repofix eval --dataset evals/heldout.jsonl --mode mistral --verify`. Paths are relative to the current working directory. Synthetic demo mode only works with the included shop repository.

## Export or publish a draft PR

**Download review bundle** exports `proposed.patch`, `reproduction_test.py`, `PR_DRAFT.md`, and a complete `run.json`. Review the test and patch and edit the PR description as needed.

Optional publishing requires Git, the GitHub CLI (`gh auth login`), and a clean checkout of **your fork**. Extract the bundle to a folder, then:

```sh
python scripts/publish_pr.py --repo /path/to/your/fork --bundle /path/to/extracted/bundle --branch repofix/discount --title "Fix discount calculation" --approve
```

`--approve` explicitly authorizes creating a local branch, applying the reviewed patch, committing, pushing to `origin`, and opening a draft PR. The script applies only `proposed.patch`; add the reviewed reproduction test to the patch before publishing if you want it included in the PR. No publish occurs from the web UI. If a Git/GitHub command fails, inspect its error and the checkout: earlier branch/commit/push steps may already have completed. Publishing is not automatically rolled back.

## Demo video and resume

A useful 90-second recording: show a broken issue; run Mistral; inspect file citations and traces; explain the patch; run before/after verification; download the review bundle; finish with real held-out results and one failure. The included `DEMO_SCRIPT.md` provides a recording outline.

Resume template (fill only with measurements you actually collected):

> Built a Mistral-powered repository investigation agent with BM25 retrieval, schema-validated tool use, isolated regression testing, and persistent traces; evaluated on [N] held-out issues with [X]% independently verified fixes and [Y] median tokens per investigation.

## Troubleshooting

- **No key / 401:** add `MISTRAL_API_KEY` to `.env` and restart from the project directory.
- **403 / unavailable model:** select a model enabled for your Mistral account.
- **429:** wait for quota recovery; decrease step/output budgets. Free limits are provider-controlled.
- **No validated finding:** inspect the Trace tab; narrow the issue and repository scope. Failure is recorded, not silently converted to a success.
- **Docker missing/image missing:** start Docker and run the image build command.
- **Import errors during verification:** add the project's dependencies to the sandbox image and verify its import layout. Tests assume the selected repository root is on `PYTHONPATH`.
- **Port 3000 in use:** activate the environment and run `repofix serve --port 3100`.

## Validation status

See `VALIDATION.md` for checks actually performed for this delivered package. A live Mistral API call requires your key; none is bundled. The optional GitHub publishing step requires your account and has not been used to publish anything.

## Public Python demo

This repository includes a Render Blueprint in `render.yaml`. Put this folder's contents at the root of your GitHub repository, then connect that repository as a Blueprint on Render. Render supplies a shareable `onrender.com` URL after deployment.

The hosted app runs the same FastAPI app and Python investigation code for the three scripted shop examples. Public mode requires no API key and does not save runs. Use the local app for live model investigations, run history, exports, and Docker verification.
