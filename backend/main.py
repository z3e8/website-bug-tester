"""
FastAPI app: serves the static frontend and streams test progress via SSE.

Run from the project root:
  uvicorn backend.main:app --reload --host 127.0.0.1 --port 8765
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from .agent import run_test
from .reporter import generate_report

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT / "frontend"
REPORTS_DIR = ROOT / "reports"

app = FastAPI(title="website-bug-tester")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, default=str)}\n\n"


@app.get("/api/run-stream")
async def run_stream(
    url: str = Query(..., min_length=4, description="Page URL to test"),
    test: str = Query("general", pattern="^(signup|checkout|general)$"),
    task: str | None = Query(None, description="Optional custom task (overrides preset test)"),
    record_video: bool = Query(False),
):
    """Server-Sent Events stream: live agent steps, then step results, bugs, and summary."""

    raw = (task or "").strip()
    custom_task = raw if raw else None

    async def event_gen():
        queue: asyncio.Queue = asyncio.Queue()
        result_holder: dict = {}
        error_holder: list[BaseException] = []

        async def worker() -> None:
            try:
                result_holder["run"] = await run_test(
                    url=url,
                    test_type=test,
                    custom_task=custom_task,
                    record_video=record_video,
                    event_queue=queue,
                    quiet=True,
                )
            except BaseException as e:
                error_holder.append(e)
            finally:
                await queue.put(None)

        job = asyncio.create_task(worker())

        while True:
            item = await queue.get()
            if item is None:
                break
            yield _sse(item)

        await job

        if error_holder:
            err = error_holder[0]
            yield _sse({"type": "error", "message": str(err)})
            yield _sse({"type": "stream_end"})
            return

        run = result_holder.get("run")
        if run is None:
            yield _sse({"type": "error", "message": "Run finished without a result."})
            yield _sse({"type": "stream_end"})
            return

        try:
            REPORTS_DIR.mkdir(parents=True, exist_ok=True)
            md_path, html_path = generate_report(run, REPORTS_DIR)
            yield _sse(
                {
                    "type": "report_saved",
                    "markdown": str(md_path.relative_to(ROOT)),
                    "html": str(html_path.relative_to(ROOT)),
                }
            )
        except Exception as e:
            yield _sse({"type": "warning", "message": f"Could not save report files: {e}"})

        yield _sse({"type": "stream_end"})

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/health")
async def health():
    return {"ok": True}


if FRONTEND_DIR.is_dir():
    app.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_DIR), html=True),
        name="frontend",
    )
