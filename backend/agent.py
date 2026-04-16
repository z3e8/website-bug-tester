"""
Core agent: uses browser-use to run test flows and returns structured results.
"""

import asyncio
import base64
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from browser_use import Agent, Browser, ChatAnthropic
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

load_dotenv()

console = Console()

# ---------------------------------------------------------------------------
# Task prompts
# ---------------------------------------------------------------------------

TASK_PROMPTS = {
    "signup": """\
You are a QA engineer testing the signup/registration flow on {url}.

Steps to follow:
1. Navigate to {url}
2. Find the signup, register, or "create account" button/link
3. Fill out the signup form with these test credentials:
   - Email: qa_test_{ts}@example.com
   - Password: TestPass123!
   - Name: QA Tester (if asked)
4. Submit the form
5. Observe the result — did it succeed? Any error messages? Broken UI?

After each action, note exactly what you did and what happened.
Note any JavaScript console errors you see mentioned in page content.
At the very end write a clear SUMMARY that starts with PASSED or FAILED.
List each bug found as: - [High/Medium/Low] <description>""",

    "checkout": """\
You are a QA engineer testing the checkout/purchase flow on {url}.

Steps to follow:
1. Navigate to {url}
2. Browse to find a product or item for sale
3. Add it to the cart or basket
4. Proceed to checkout
5. Observe the result — did the flow work? Any errors? Broken UI?

Use test values if payment details are required (card: 4242 4242 4242 4242, any future expiry, any CVV).
Note every action and result.
At the very end write a clear SUMMARY that starts with PASSED or FAILED.
List each bug found as: - [High/Medium/Low] <description>""",

    "general": """\
You are a QA engineer doing a general health check on {url}.

Steps to follow:
1. Navigate to {url} and confirm the homepage loads correctly
2. Check for broken images, layout issues, or error messages on the page
3. Click through the main navigation links — note any that are broken or 404
4. Try the site's primary action (sign up, search, browse, etc.)
5. Look for JavaScript errors mentioned anywhere on the page

Note every action and result.
At the very end write a clear SUMMARY of overall site health.
List each bug/issue found as: - [High/Medium/Low] <description>""",
}

CUSTOM_TASK_WRAPPER = """\
You are a QA engineer testing {url}.

Your specific task: {task}

As you work through the task:
- Note every action you take and every result you observe
- Look for error messages, broken UI, console errors, unexpected behavior
- At the very end write a clear SUMMARY that starts with PASSED or FAILED
- List each bug found as: - [High/Medium/Low] <description>"""


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class TestStep:
    num: int
    action: str
    result: str
    screenshot: str | None = None  # relative path to saved screenshot
    is_error: bool = False


@dataclass
class TestRun:
    url: str
    test_type: str
    passed: bool | None  # None = inconclusive
    steps: list[TestStep] = field(default_factory=list)
    console_errors: list[str] = field(default_factory=list)
    summary: str = ""
    video_path: str | None = None
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%Y%m%d_%H%M%S"))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _format_action(action) -> str:
    """Turn a browser-use action into a human-readable string."""
    if not isinstance(action, dict):
        return str(action)
    parts = []
    for name, params in action.items():
        readable = {
            "go_to_url": lambda p: f"Navigate → {p.get('url', '')}",
            "click_element": lambda p: f"Click element #{p.get('index', '')}",
            "input_text": lambda p: f"Type '{p.get('text', '')}'",
            "extract_content": lambda p: "Extract page content",
            "scroll_down": lambda p: "Scroll down",
            "scroll_up": lambda p: "Scroll up",
            "go_back": lambda p: "Go back",
            "done": lambda p: f"Done — {p.get('text', '')}",
        }
        formatter = readable.get(name)
        if formatter and isinstance(params, dict):
            parts.append(formatter(params))
        elif isinstance(params, dict):
            detail = ", ".join(f"{k}={v!r}" for k, v in list(params.items())[:3])
            parts.append(f"{name}({detail})")
        else:
            parts.append(f"{name}")
    return "; ".join(parts) if parts else "observe"


_BUG_LINE_RE = re.compile(
    r"^\s*-\s*\[(High|Medium|Low)\]\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE
)


def _parse_bugs_from_text(text: str) -> list[dict]:
    """Extract bug lines like '- [High] description' from agent output."""
    out: list[dict] = []
    for m in _BUG_LINE_RE.finditer(text or ""):
        out.append(
            {"severity": m.group(1).capitalize(), "description": m.group(2).strip()}
        )
    return out


def _emit_event_sync(queue: asyncio.Queue | None, payload: dict) -> None:
    """Schedule a queue put from sync code (e.g. browser-use step callback)."""
    if queue is None:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(queue.put(payload))


async def _stream_put(queue: asyncio.Queue | None, payload: dict) -> None:
    if queue is None:
        return
    await queue.put(payload)


def _make_step_callback(
    event_queue: asyncio.Queue | None, *, quiet: bool
) -> Callable:
    """Returns a callback that prints live step output via Rich and/or streams events."""

    def on_step(state, output, step_num: int) -> None:
        action_label = "thinking..."
        try:
            if output and output.action:
                actions = output.action
                if actions:
                    action_label = _format_action(
                        actions[0] if isinstance(actions[0], dict) else {str(actions[0]): {}}
                    )
        except Exception:
            pass

        url_hint = ""
        current_url = ""
        try:
            if state and state.url:
                current_url = state.url
                url_hint = (
                    f"[dim] ({state.url[:60]}...)[/dim]"
                    if len(state.url) > 60
                    else f"[dim] ({state.url})[/dim]"
                )
        except Exception:
            pass

        if not quiet:
            console.print(f"  [bold cyan][{step_num:2d}][/bold cyan] {action_label}{url_hint}")

        _emit_event_sync(
            event_queue,
            {
                "type": "agent_step",
                "step": step_num,
                "action": action_label,
                "url": current_url,
            },
        )

    return on_step


# ---------------------------------------------------------------------------
# Agent runner
# ---------------------------------------------------------------------------


async def run_test(
    url: str,
    test_type: str = "general",
    custom_task: str | None = None,
    record_video: bool = False,
    event_queue: asyncio.Queue | None = None,
    quiet: bool = False,
) -> TestRun:
    if not custom_task and test_type not in TASK_PROMPTS:
        raise ValueError(f"Unknown test type: {test_type!r}. Choose from {list(TASK_PROMPTS)}")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    screenshots_dir = Path("screenshots") / ts
    screenshots_dir.mkdir(parents=True, exist_ok=True)

    # Build task prompt
    if custom_task:
        task = CUSTOM_TASK_WRAPPER.format(url=url, task=custom_task)
        display_type = "custom"
    else:
        task = TASK_PROMPTS[test_type].format(url=url, ts=ts)
        display_type = test_type

    model = os.getenv("MODEL", "claude-opus-4-6")
    llm = ChatAnthropic(model=model, api_key=os.environ["ANTHROPIC_API_KEY"], temperature=0)

    headless = os.getenv("HEADLESS", "false").lower() == "true"

    # browser-use 0.12+: Browser is BrowserSession; pass headless / record_video_dir directly
    video_dir: Path | None = None
    if record_video:
        video_dir = Path("videos") / ts
        video_dir.mkdir(parents=True, exist_ok=True)

    browser_kw: dict = {"headless": headless}
    if video_dir is not None:
        browser_kw["record_video_dir"] = str(video_dir)
    browser = Browser(**browser_kw)

    if quiet:
        pass
    else:
        console.print(f"  [dim]Model  :[/dim] {model}")
        console.print(f"  [dim]Browser:[/dim] {'headless' if headless else 'visible'}")
        console.print(f"  [dim]Test   :[/dim] {display_type} on {url}")
        if record_video:
            console.print(f"  [dim]Video  :[/dim] {video_dir}")
        console.print()

    await _stream_put(
        event_queue,
        {
            "type": "run_start",
            "url": url,
            "test_type": display_type,
            "model": model,
            "headless": headless,
            "record_video": record_video,
        },
    )

    step_callback = _make_step_callback(event_queue, quiet=quiet)

    try:
        agent = Agent(
            task=task,
            llm=llm,
            browser=browser,
            register_new_step_callback=step_callback,
        )
    except TypeError:
        # Older browser-use without register_new_step_callback
        agent = Agent(task=task, llm=llm, browser=browser)

    history = await agent.run(max_steps=30)

    run = TestRun(url=url, test_type=display_type, passed=None, timestamp=ts)

    # Collect console errors from action results
    console_errors: list[str] = []
    for item in history.history:
        if item.result:
            for r in item.result:
                if r.error:
                    console_errors.append(r.error)
    run.console_errors = console_errors

    # Build steps from history
    for i, item in enumerate(history.history):
        action_str = "think/observe"
        try:
            if item.model_output and item.model_output.action:
                action_str = "; ".join(
                    _format_action(a) for a in item.model_output.action
                )
        except Exception:
            pass

        result_parts: list[str] = []
        has_error = False
        if item.result:
            for r in item.result:
                if r.extracted_content:
                    result_parts.append(r.extracted_content)
                if r.error:
                    result_parts.append(f"ERROR: {r.error}")
                    has_error = True

        result_str = " | ".join(result_parts) if result_parts else "ok"
        run.steps.append(TestStep(num=i + 1, action=action_str, result=result_str, is_error=has_error))

    # Save screenshots
    try:
        screenshots = history.screenshots()
        for i, b64 in enumerate(screenshots):
            if b64 and i < len(run.steps):
                path = screenshots_dir / f"step_{i + 1:02d}.png"
                path.write_bytes(base64.b64decode(b64))
                run.steps[i].screenshot = str(path)
    except Exception as e:
        if not quiet:
            console.print(f"[yellow]  [warn] Screenshots unavailable: {e}[/yellow]")
        await _stream_put(
            event_queue,
            {"type": "warning", "message": f"Screenshots unavailable: {e}"},
        )

    # Find video file
    if record_video and video_dir:
        videos = list(video_dir.glob("*.webm"))
        if videos:
            run.video_path = str(videos[0])

    # Summary + pass/fail from final result
    final = history.final_result() or ""
    run.summary = final.strip()
    lower = final.lower()
    if "passed" in lower:
        run.passed = True
    elif "failed" in lower or "fail" in lower:
        run.passed = False

    try:
        await browser.close()
    except Exception:
        pass

    # Stream structured step results and parsed bugs (after agent + browser finished)
    for step in run.steps:
        await _stream_put(
            event_queue,
            {
                "type": "step_result",
                "num": step.num,
                "action": step.action,
                "result": step.result,
                "is_error": step.is_error,
            },
        )
        for bug in _parse_bugs_from_text(step.result):
            await _stream_put(
                event_queue,
                {
                    "type": "bug",
                    "step": step.num,
                    "severity": bug["severity"],
                    "description": bug["description"],
                },
            )

    for err in run.console_errors:
        await _stream_put(event_queue, {"type": "console_error", "message": err})

    await _stream_put(
        event_queue,
        {
            "type": "run_complete",
            "passed": run.passed,
            "summary": run.summary,
            "step_count": len(run.steps),
            "timestamp": run.timestamp,
        },
    )

    return run
