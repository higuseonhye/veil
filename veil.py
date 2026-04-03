#!/usr/bin/env python3
"""
VEIL — Repo Understanding Engine
Understand what you built (including AI-assisted code).

Usage:
    python veil.py <github_url_or_local_path>
"""

import sys
import argparse
from ingester.repo_ingester import RepoIngester
from analyzer.repo_analyzer import LLMBillingError, RepoAnalyzer, current_provider
from reporter.report_generator import ReportGenerator


def main():
    parser = argparse.ArgumentParser(
        description="VEIL — explain your repo back to you"
    )
    parser.add_argument("target", help="GitHub URL or local repo path")
    parser.add_argument("--output", default="report.md", help="Output report filename")
    args = parser.parse_args()

    print(f"\nVEIL starting...\n")
    print(f"Target: {args.target}\n")

    print("[1/3] Ingesting repo...")
    ingester = RepoIngester(args.target)
    repo_data = ingester.ingest()
    print(f"   OK Files: {repo_data['file_count']}")
    print(f"   OK Commits: {repo_data['commit_count']}")
    print(f"   OK Languages: {', '.join(repo_data['languages'])}\n")

    print("[2/3] Analyzing...")
    if current_provider() == "offline":
        print("   (Offline: no API keys — heuristic summary from README, files, commits)")
    analyzer = RepoAnalyzer(repo_data)
    try:
        analysis = analyzer.analyze()
    except LLMBillingError as e:
        print(f"\nLLM billing / quota: {e}\n")
        print("   OpenAI: https://platform.openai.com/account/billing")
        print("   Anthropic: https://console.anthropic.com/settings/plans")
        print("   To run without APIs: unset keys or set VEIL_LLM_PROVIDER=offline\n")
        sys.exit(1)
    print(f"   OK Analysis complete\n")

    print("[3/3] Generating report...")
    reporter = ReportGenerator(repo_data, analysis)
    report = reporter.generate(output_path=args.output)
    print(f"   OK Report saved: {args.output}\n")

    print("=" * 50)
    print(report[:500] + "..." if len(report) > 500 else report)
    print("=" * 50)
    print(f"\nDone. Full report: {args.output}\n")


if __name__ == "__main__":
    main()
