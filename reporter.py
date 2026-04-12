"""
Generates a markdown bug report from a TestRun result.
"""

from datetime import datetime
from pathlib import Path

from agent import TestRun


def _status_badge(passed: bool | None) -> str:
    if passed is True:
        return "✅ PASSED"
    if passed is False:
        return "❌ FAILED"
    return "⚠️  INCONCLUSIVE"


def generate_report(run: TestRun, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / f"{run.timestamp}_{run.test_type}.md"

    date_str = datetime.strptime(run.timestamp, "%Y%m%d_%H%M%S").strftime("%Y-%m-%d %H:%M:%S")
    status = _status_badge(run.passed)

    lines = [
        f"# Bug Report: {run.test_type.capitalize()} Flow",
        "",
        f"**URL:** {run.url}  ",
        f"**Date:** {date_str}  ",
        f"**Result:** {status}  ",
        "",
        "---",
        "",
        "## Steps",
        "",
    ]

    for step in run.steps:
        lines.append(f"### Step {step.num}")
        lines.append(f"**Action:** `{step.action}`  ")
        lines.append(f"**Result:** {step.result}  ")
        if step.screenshot:
            # Use relative path from report location
            rel = Path(step.screenshot)
            lines.append(f"**Screenshot:** [{rel.name}](../{rel})  ")
        lines.append("")

    lines += [
        "---",
        "",
        "## Summary",
        "",
        run.summary if run.summary else "_No summary available._",
        "",
    ]

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path
