"""
Generates bug reports (Markdown + HTML) from a TestRun result.
"""

import base64
import html
from datetime import datetime
from pathlib import Path

from .agent import TestRun

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _status_label(passed: bool | None) -> str:
    if passed is True:
        return "PASSED"
    if passed is False:
        return "FAILED"
    return "INCONCLUSIVE"


def _status_emoji(passed: bool | None) -> str:
    if passed is True:
        return "✅"
    if passed is False:
        return "❌"
    return "⚠️"


def _fmt_date(timestamp: str) -> str:
    return datetime.strptime(timestamp, "%Y%m%d_%H%M%S").strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------------------
# Markdown report
# ---------------------------------------------------------------------------


def _write_markdown(run: TestRun, path: Path) -> None:
    status = f"{_status_emoji(run.passed)} {_status_label(run.passed)}"
    lines = [
        f"# Bug Report: {run.test_type.capitalize()} Flow",
        "",
        f"**URL:** {run.url}  ",
        f"**Date:** {_fmt_date(run.timestamp)}  ",
        f"**Result:** {status}  ",
        "",
        "---",
        "",
        "## Steps",
        "",
    ]

    for step in run.steps:
        prefix = "❌ " if step.is_error else ""
        lines.append(f"### {prefix}Step {step.num}")
        lines.append(f"**Action:** `{step.action}`  ")
        lines.append(f"**Result:** {step.result}  ")
        if step.screenshot:
            rel = Path(step.screenshot)
            lines.append(f"**Screenshot:** [{rel.name}](../{rel})  ")
        lines.append("")

    if run.console_errors:
        lines += ["---", "", "## Console Errors", ""]
        for err in run.console_errors:
            lines.append(f"- `{err}`")
        lines.append("")

    lines += [
        "---",
        "",
        "## Summary",
        "",
        run.summary if run.summary else "_No summary available._",
        "",
    ]

    if run.video_path:
        lines += ["---", "", f"**Recording:** [{Path(run.video_path).name}](../{run.video_path})  ", ""]

    path.write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------------------
# HTML report
# ---------------------------------------------------------------------------

_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: #f8fafc;
  color: #1e293b;
  padding: 2rem;
  line-height: 1.6;
}
.container { max-width: 900px; margin: 0 auto; }

/* Header */
.header {
  background: #0f172a;
  color: #f1f5f9;
  border-radius: 12px;
  padding: 2rem;
  margin-bottom: 2rem;
}
.header h1 { font-size: 1.5rem; font-weight: 700; margin-bottom: 0.75rem; }
.meta { display: flex; flex-wrap: wrap; gap: 1rem; font-size: 0.875rem; color: #94a3b8; }
.meta span strong { color: #e2e8f0; }
.badge {
  display: inline-block;
  padding: 0.3rem 0.9rem;
  border-radius: 999px;
  font-size: 0.875rem;
  font-weight: 600;
  margin-top: 1rem;
}
.badge-passed  { background: #dcfce7; color: #15803d; }
.badge-failed  { background: #fee2e2; color: #b91c1c; }
.badge-inconclusive { background: #fef9c3; color: #a16207; }

/* Steps */
.section-title {
  font-size: 1.1rem;
  font-weight: 700;
  color: #475569;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin: 2rem 0 1rem;
}
.step {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 1.25rem;
  margin-bottom: 0.875rem;
}
.step.has-error { border-left: 4px solid #ef4444; }
.step-header { display: flex; align-items: center; gap: 0.75rem; margin-bottom: 0.5rem; }
.step-num {
  background: #e2e8f0;
  color: #475569;
  font-size: 0.75rem;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}
.step.has-error .step-num { background: #fee2e2; color: #b91c1c; }
.step-action { font-family: "Fira Code", "Courier New", monospace; font-size: 0.82rem; background: #f8fafc; padding: 0.3rem 0.6rem; border-radius: 4px; color: #334155; }
.step-result { font-size: 0.875rem; color: #475569; margin-top: 0.5rem; }
.step-result.error-text { color: #b91c1c; }
.screenshot { margin-top: 0.75rem; }
.screenshot img { max-width: 100%; border: 1px solid #e2e8f0; border-radius: 6px; display: block; }

/* Console errors */
.console-errors { background: #fff; border: 1px solid #fca5a5; border-radius: 10px; padding: 1.25rem; margin-bottom: 1rem; }
.console-errors h3 { font-size: 0.875rem; color: #b91c1c; font-weight: 700; margin-bottom: 0.5rem; }
.console-errors ul { padding-left: 1.25rem; }
.console-errors li { font-family: monospace; font-size: 0.82rem; color: #374151; margin-bottom: 0.25rem; }

/* Summary */
.summary {
  background: #fff;
  border-left: 4px solid #6366f1;
  border-radius: 0 10px 10px 0;
  padding: 1.25rem 1.5rem;
  white-space: pre-wrap;
  font-size: 0.9rem;
  line-height: 1.7;
}

/* Video */
.video-link { font-size: 0.875rem; color: #6366f1; }

footer {
  margin-top: 3rem;
  text-align: center;
  font-size: 0.75rem;
  color: #94a3b8;
}
"""


def _write_html(run: TestRun, path: Path) -> None:
    status_label = _status_label(run.passed)
    badge_cls = {True: "passed", False: "failed", None: "inconclusive"}[run.passed]
    emoji = _status_emoji(run.passed)

    # Build steps HTML
    steps_html_parts: list[str] = []
    for step in run.steps:
        step_class = "step has-error" if step.is_error else "step"
        result_class = "step-result error-text" if step.is_error else "step-result"

        screenshot_html = ""
        if step.screenshot:
            p = Path(step.screenshot)
            if p.exists():
                b64 = base64.b64encode(p.read_bytes()).decode()
                screenshot_html = (
                    f'<div class="screenshot">'
                    f'<img src="data:image/png;base64,{b64}" alt="Step {step.num} screenshot">'
                    f'</div>'
                )

        steps_html_parts.append(f"""
    <div class="{step_class}">
      <div class="step-header">
        <span class="step-num">Step {step.num}</span>
        <span class="step-action">{html.escape(step.action)}</span>
      </div>
      <div class="{result_class}">{html.escape(step.result)}</div>
      {screenshot_html}
    </div>""")

    steps_html = "\n".join(steps_html_parts)

    # Console errors section
    console_html = ""
    if run.console_errors:
        items = "\n".join(f"<li>{html.escape(e)}</li>" for e in run.console_errors)
        console_html = f"""
    <div class="section-title">Console Errors</div>
    <div class="console-errors">
      <ul>{items}</ul>
    </div>"""

    # Video link
    video_html = ""
    if run.video_path:
        video_html = f'<p class="video-link">🎥 <a href="../{html.escape(run.video_path)}">Watch recording</a></p>'

    summary_safe = html.escape(run.summary) if run.summary else "<em>No summary available.</em>"

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Bug Report — {html.escape(run.test_type)} — {html.escape(run.url)}</title>
  <style>{_CSS}</style>
</head>
<body>
<div class="container">

  <div class="header">
    <h1>Bug Report: {html.escape(run.test_type.capitalize())} Flow</h1>
    <div class="meta">
      <span><strong>URL</strong> {html.escape(run.url)}</span>
      <span><strong>Date</strong> {_fmt_date(run.timestamp)}</span>
      <span><strong>Steps</strong> {len(run.steps)}</span>
    </div>
    <div class="badge badge-{badge_cls}">{emoji} {status_label}</div>
  </div>

  <div class="section-title">Steps ({len(run.steps)})</div>
  {steps_html}

  {console_html}

  <div class="section-title">Summary</div>
  <div class="summary">{summary_safe}</div>

  {video_html}

  <footer>Generated by website-bug-tester</footer>

</div>
</body>
</html>"""

    path.write_text(doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_report(run: TestRun, output_dir: Path) -> tuple[Path, Path]:
    """Write both markdown and HTML reports. Returns (md_path, html_path)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{run.timestamp}_{run.test_type}"

    md_path = output_dir / f"{stem}.md"
    html_path = output_dir / f"{stem}.html"

    _write_markdown(run, md_path)
    _write_html(run, html_path)

    return md_path, html_path
