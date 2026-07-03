# Project Architecture

This project is an AI-driven website QA runner with two interfaces:

- a **CLI** (`run.py`) for direct test execution
- a **Web UI + API** (`backend/main.py` + `frontend/index.html`) for live streaming progress via Server-Sent Events (SSE)

At its core, both paths call the same agent runtime in `backend/agent.py`, then generate reports through `backend/reporter.py`.

## High-Level Diagram

```mermaid
flowchart LR
    User[User]
    CLI[CLI: run.py]
    UI[Browser UI: frontend/index.html]
    API[FastAPI: backend/main.py]
    Agent[Agent Runtime: backend/agent.py]
    LLM[Anthropic Model via ChatAnthropic]
    BrowserUse[browser-use + Playwright Browser]
    Reporter[Report Generator: backend/reporter.py]
    Reports[(reports/*.md + *.html)]
    Shots[(screenshots/<timestamp>/*.png)]
    Videos[(videos/<timestamp>/*.webm)]

    User -->|run command| CLI
    User -->|open app| UI
    UI -->|GET /api/run-stream| API
    CLI -->|calls run_test(...)| Agent
    API -->|calls run_test(..., event_queue)| Agent
    Agent --> LLM
    Agent --> BrowserUse
    BrowserUse --> Shots
    BrowserUse --> Videos
    Agent -->|TestRun result| Reporter
    Reporter --> Reports
    API -->|SSE events + report paths| UI
    CLI -->|print paths/status| User
    UI -->|shows steps, bugs, summary| User
```

## Core Components

- `run.py`
  - CLI entrypoint.
  - Parses URL, test type (`general` / `signup` / `checkout`), custom task, output directory, and video flag.
  - Executes `run_test(...)` and then `generate_report(...)`.
  - Prints final status, counts, and artifact locations.

- `backend/main.py`
  - FastAPI app for web usage.
  - Exposes:
    - `GET /api/run-stream`: streams run progress/results as SSE.
    - `GET /api/health`: health check.
  - Mounts `frontend/` as static files at `/`.
  - Uses an async queue to stream events emitted during test execution.

- `frontend/index.html`
  - Single-page UI (HTML/CSS/vanilla JS).
  - Creates an `EventSource` to `/api/run-stream`.
  - Displays live event feed:
    - `run_start`, `agent_step`, `step_result`, `bug`, `console_error`, `run_complete`, `report_saved`, etc.
  - Shows final summary badge and status panel.

- `backend/agent.py`
  - Shared execution engine used by both CLI and API.
  - Builds task prompt (preset flows or custom task).
  - Creates `ChatAnthropic` + `Browser` instances and runs `browser_use.Agent`.
  - Captures action/result history into structured dataclasses:
    - `TestStep`
    - `TestRun`
  - Saves screenshots and optional video references.
  - Parses bug lines from model output (`- [High|Medium|Low] ...`).
  - Emits structured progress events when an event queue is provided.

- `backend/reporter.py`
  - Converts `TestRun` into:
    - Markdown report (`reports/<timestamp>_<type>.md`)
    - HTML report (`reports/<timestamp>_<type>.html`)
  - HTML report embeds screenshots as base64 for portability.

## Runtime Flows

### 1) CLI Flow

1. User runs `python run.py <url> ...`.
2. `run.py` calls `backend.agent.run_test(...)`.
3. Agent executes browser actions with model guidance.
4. Agent returns a `TestRun`.
5. `run.py` calls `backend.reporter.generate_report(...)`.
6. CLI prints pass/fail, step count, and report paths.

### 2) Web UI Flow

1. User opens the frontend served by FastAPI.
2. UI submits test parameters to `GET /api/run-stream`.
3. API starts `run_test(...)` in a worker task with an async event queue.
4. As steps execute, API streams SSE events to the browser.
5. After completion, API generates reports and emits `report_saved`.
6. API emits `stream_end`; UI closes the stream and shows final summary.

## Data and Artifacts

- `TestRun` (in-memory run aggregate)
  - URL, test type, pass/fail/inconclusive, steps, console errors, summary, timestamp, optional video path.
- `TestStep` (in-memory step detail)
  - Step number, action description, result text, optional screenshot path, error flag.
- Output directories (created on demand)
  - `reports/`: markdown + HTML reports.
  - `screenshots/<timestamp>/`: per-step PNG screenshots.
  - `videos/<timestamp>/`: optional browser recording (`.webm`).

## Configuration

Environment variables used by the runtime:

- `ANTHROPIC_API_KEY` (required)
- `MODEL` (default: `claude-opus-4-6`)
- `HEADLESS` (default: `false`)

## Design Notes

- **Single execution core:** both CLI and Web UI reuse `run_test(...)`, so behavior is consistent across interfaces.
- **Streaming-first web path:** SSE provides immediate visibility into long-running agent steps without polling.
- **Loose coupling:** reporting is separated from execution, making it easy to add alternative report formats later.
- **Prompt-driven test modes:** preset workflows are implemented as task templates, with a custom task override for ad hoc QA.
