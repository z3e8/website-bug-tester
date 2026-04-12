"""
Core agent: uses browser-use to run test flows and returns structured results.
"""

import asyncio
import base64
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from browser_use import Agent, Browser, BrowserConfig
from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic

load_dotenv()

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

Be thorough. After each action note what you did and what happened.
At the very end, write a clear summary starting with PASSED or FAILED and explain why.
List any bugs or unexpected behavior you found.""",

    "checkout": """\
You are a QA engineer testing the checkout/purchase flow on {url}.

Steps to follow:
1. Navigate to {url}
2. Browse to find a product or item for sale
3. Add it to the cart or basket
4. Proceed to checkout
5. Observe the result — did the flow work? Any errors? Broken UI?

If forms require payment details, use test values (e.g. card 4242 4242 4242 4242).
Note every action and result.
At the very end, write a clear summary starting with PASSED or FAILED and explain why.
List any bugs or unexpected behavior you found.""",

    "general": """\
You are a QA engineer doing a general health check on {url}.

Steps to follow:
1. Navigate to {url} and confirm the homepage loads
2. Check for broken images, layout issues, or console errors
3. Click through the main navigation links — do they all work?
4. Try the site's primary action (sign up, search, browse, etc.)
5. Note any error messages, dead links, or broken UI

Note every action and result.
At the very end, write a clear summary of the overall site health.
List any bugs or issues you found, ordered by severity.""",
}


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class TestStep:
    num: int
    action: str
    result: str
    screenshot: str | None = None  # relative path to saved screenshot


@dataclass
class TestRun:
    url: str
    test_type: str
    passed: bool | None  # None = inconclusive
    steps: list[TestStep] = field(default_factory=list)
    summary: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%Y%m%d_%H%M%S"))


# ---------------------------------------------------------------------------
# Agent runner
# ---------------------------------------------------------------------------


def _format_action(action_dict: dict) -> str:
    """Turn a browser-use action dict into a readable string."""
    parts = []
    for name, params in action_dict.items():
        if isinstance(params, dict):
            detail = ", ".join(f"{k}={v!r}" for k, v in params.items())
            parts.append(f"{name}({detail})")
        else:
            parts.append(f"{name}({params!r})")
    return "; ".join(parts) if parts else "observe"


async def run_test(url: str, test_type: str = "general") -> TestRun:
    if test_type not in TASK_PROMPTS:
        raise ValueError(f"Unknown test type: {test_type!r}. Choose from {list(TASK_PROMPTS)}")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    screenshots_dir = Path("screenshots") / ts
    screenshots_dir.mkdir(parents=True, exist_ok=True)

    task = TASK_PROMPTS[test_type].format(url=url, ts=ts)

    model = os.getenv("MODEL", "claude-opus-4-6")
    llm = ChatAnthropic(
        model=model,
        api_key=os.environ["ANTHROPIC_API_KEY"],
        temperature=0,
    )

    headless = os.getenv("HEADLESS", "false").lower() == "true"
    browser = Browser(config=BrowserConfig(headless=headless))

    print(f"  Model  : {model}")
    print(f"  Browser: {'headless' if headless else 'visible'}")
    print(f"  Task   : {test_type} on {url}")
    print()

    agent = Agent(task=task, llm=llm, browser=browser)
    history = await agent.run(max_steps=30)

    run = TestRun(url=url, test_type=test_type, passed=None, timestamp=ts)

    # Build steps from history
    for i, item in enumerate(history.history):
        # Describe the action(s) taken
        action_str = "think/observe"
        if item.model_output and item.model_output.action:
            action_str = "; ".join(
                _format_action(a) if isinstance(a, dict) else str(a)
                for a in item.model_output.action
            )

        # Collect results
        result_parts = []
        if item.result:
            for r in item.result:
                if r.extracted_content:
                    result_parts.append(r.extracted_content)
                if r.error:
                    result_parts.append(f"ERROR: {r.error}")
        result_str = " | ".join(result_parts) if result_parts else "ok"

        run.steps.append(TestStep(num=i + 1, action=action_str, result=result_str))

    # Save screenshots
    try:
        screenshots = history.screenshots()
        for i, b64 in enumerate(screenshots):
            if b64 and i < len(run.steps):
                path = screenshots_dir / f"step_{i + 1:02d}.png"
                path.write_bytes(base64.b64decode(b64))
                run.steps[i].screenshot = str(path)
    except Exception as e:
        print(f"  [warn] Could not save screenshots: {e}")

    # Summary + pass/fail
    final = history.final_result() or ""
    run.summary = final.strip()
    lower = final.lower()
    if "passed" in lower:
        run.passed = True
    elif "failed" in lower or "fail" in lower:
        run.passed = False

    await browser.close()
    return run
