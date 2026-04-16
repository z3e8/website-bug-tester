#!/usr/bin/env python3
"""
CLI entry point for website-bug-tester.

Usage:
    python run.py <url> [options]

Examples:
    python run.py https://example.com
    python run.py https://myapp.com --test signup
    python run.py https://myapp.com --task "test if a user can reset their password"
    python run.py https://myshop.com --test checkout --video
"""

import argparse
import asyncio
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

from backend.agent import run_test
from backend.reporter import generate_report

console = Console()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="AI-powered website bug tester",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python run.py https://example.com
  python run.py https://myapp.com --test signup
  python run.py https://myapp.com --task "test if a user can log in and see a dashboard"
  python run.py https://myshop.com --test checkout --video
        """,
    )
    parser.add_argument("url", help="Website URL to test")

    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--test",
        choices=["signup", "checkout", "general"],
        default="general",
        metavar="TYPE",
        help="Preset flow: signup, checkout, general (default: general)",
    )
    mode.add_argument(
        "--task",
        metavar="DESCRIPTION",
        help='Natural language task, e.g. "test if a user can reset their password"',
    )

    parser.add_argument(
        "--output",
        default="reports",
        metavar="DIR",
        help="Output directory for reports (default: reports/)",
    )
    parser.add_argument(
        "--video",
        action="store_true",
        help="Record a video of the browser session (saved to videos/)",
    )
    args = parser.parse_args()

    console.print()
    console.print(Rule("[bold]website-bug-tester[/bold]"))
    console.print()

    try:
        result = asyncio.run(
            run_test(
                url=args.url,
                test_type=args.test,
                custom_task=args.task,
                record_video=args.video,
            )
        )
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted.[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[bold red]Error:[/bold red] {e}")
        sys.exit(1)

    console.print()
    console.print(Rule())

    md_path, html_path = generate_report(result, Path(args.output))

    if result.passed is True:
        status_str = "[bold green]✅ PASSED[/bold green]"
    elif result.passed is False:
        status_str = "[bold red]❌ FAILED[/bold red]"
    else:
        status_str = "[bold yellow]⚠️  INCONCLUSIVE[/bold yellow]"

    screenshots = [s.screenshot for s in result.steps if s.screenshot]

    lines = [
        f"Result    : {status_str}",
        f"Steps     : {len(result.steps)}",
        f"Report    : {html_path}",
        f"           {md_path}",
    ]
    if screenshots:
        lines.append(f"Screenshots: {len(screenshots)} → screenshots/{result.timestamp}/")
    if result.video_path:
        lines.append(f"Video      : {result.video_path}")
    if result.console_errors:
        lines.append(f"JS Errors  : {len(result.console_errors)}")

    for line in lines:
        console.print(f"  {line}")

    console.print()


if __name__ == "__main__":
    main()
