#!/usr/bin/env python3
"""
CLI entry point for website-bug-tester.

Usage:
    python run.py <url> [--test signup|checkout|general] [--output reports/]
"""

import argparse
import asyncio
import sys
from pathlib import Path

from agent import run_test
from reporter import generate_report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="AI-powered website bug tester",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python run.py https://example.com
  python run.py https://myapp.com --test signup
  python run.py https://myshop.com --test checkout
        """,
    )
    parser.add_argument("url", help="Website URL to test")
    parser.add_argument(
        "--test",
        choices=["signup", "checkout", "general"],
        default="general",
        metavar="TYPE",
        help="Flow to test: signup, checkout, general (default: general)",
    )
    parser.add_argument(
        "--output",
        default="reports",
        metavar="DIR",
        help="Directory for output reports (default: reports/)",
    )
    args = parser.parse_args()

    print()
    print("━" * 52)
    print("  website-bug-tester")
    print("━" * 52)

    try:
        result = asyncio.run(run_test(args.url, args.test))
    except KeyboardInterrupt:
        print("\n[interrupted]")
        sys.exit(1)
    except Exception as e:
        print(f"\n[error] Agent failed: {e}")
        sys.exit(1)

    print()
    print("━" * 52)

    report_path = generate_report(result, Path(args.output))

    status = "✅ PASSED" if result.passed else "❌ FAILED" if result.passed is False else "⚠️  INCONCLUSIVE"
    print(f"  Result  : {status}")
    print(f"  Steps   : {len(result.steps)}")
    print(f"  Report  : {report_path}")
    screenshots = [s.screenshot for s in result.steps if s.screenshot]
    if screenshots:
        print(f"  Screenshots: {len(screenshots)} saved to screenshots/{result.timestamp}/")
    print("━" * 52)
    print()


if __name__ == "__main__":
    main()
