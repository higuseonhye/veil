#!/usr/bin/env python3
"""
veil_batch.py — analyze many repos in one run.
Writes reports/ and dashboard_data.json for veil_dashboard.html.
"""

import json
import sys
import time
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))
from ingester.repo_ingester import RepoIngester
from analyzer.repo_analyzer import LLMBillingError, RepoAnalyzer, current_provider
from reporter.report_generator import ReportGenerator


REPOS = [
    "https://github.com/higuseonhye/agentos_mvp",
    "https://github.com/higuseonhye/agentos_reference",
    "https://github.com/higuseonhye/agentos_master",
    "https://github.com/higuseonhye/agentos",
    "https://github.com/higuseonhye/deal-lens",
    "https://github.com/higuseonhye/aicivic-mvp",
    "https://github.com/higuseonhye/mission-engine",
    "https://github.com/higuseonhye/zeroenv",
    "https://github.com/higuseonhye/worldsim-eval",
    "https://github.com/higuseonhye/agent-accountability-eval",
    "https://github.com/higuseonhye/spk_balance",
    "https://github.com/higuseonhye/agent-eval-toolkit",
    "https://github.com/higuseonhye/agenteval-quest-pack",
    "https://github.com/higuseonhye/ai-bedrock-chatbot",
    "https://github.com/higuseonhye/agent-lens",
    "https://github.com/higuseonhye/pmf-finder",
    "https://github.com/higuseonhye/judgement-engine",
    "https://github.com/higuseonhye/storyos",
    "https://github.com/higuseonhye/stage",
    "https://github.com/higuseonhye/structure-it",
    "https://github.com/higuseonhye/deciscope",
    "https://github.com/higuseonhye/odd-agentos",
    "https://github.com/higuseonhye/odd-live",
    "https://github.com/higuseonhye/odd-runway",
]


def analyze_one(url: str, reports_dir: Path) -> dict:
    name = url.split("/")[-1]
    report_path = reports_dir / f"{name}.md"

    result = {
        "name": name,
        "url": url,
        "status": "pending",
        "summary": "",
        "purpose": "",
        "languages": [],
        "file_count": 0,
        "commit_count": 0,
        "tech_stack": [],
        "what_i_didnt_know": [],
        "next_steps": [],
        "report_file": str(report_path),
        "analyzed_at": datetime.now().isoformat(),
        "error": None,
    }

    try:
        ingester = RepoIngester(url)
        repo_data = ingester.ingest()

        analyzer = RepoAnalyzer(repo_data)
        analysis = analyzer.analyze()

        reporter = ReportGenerator(repo_data, analysis)
        reporter.generate(output_path=str(report_path))

        result.update({
            "status": "done",
            "summary": analysis.get("one_line_summary", ""),
            "purpose": analysis.get("purpose", ""),
            "languages": repo_data.get("languages", []),
            "file_count": repo_data.get("file_count", 0),
            "commit_count": repo_data.get("commit_count", 0),
            "tech_stack": [t.get("name") for t in analysis.get("tech_stack", [])],
            "what_i_didnt_know": analysis.get("what_i_didnt_know", []),
            "next_steps": analysis.get("next_steps", []),
            "architecture": analysis.get("architecture", ""),
        })

    except LLMBillingError:
        raise
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)

    return result


def main():
    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)

    dashboard_data = {
        "generated_at": datetime.now().isoformat(),
        "total": len(REPOS),
        "done": 0,
        "errors": 0,
        "repos": [],
    }

    print(f"\nVEIL batch — {len(REPOS)} repos\n")
    if current_provider() == "offline":
        print("   (Offline: no API — README / files / commits heuristics only)\n")
    print("=" * 60)

    for i, url in enumerate(REPOS, 1):
        name = url.split("/")[-1]
        print(f"\n[{i}/{len(REPOS)}] {name}")
        print(f"  URL: {url}")

        start = time.time()
        try:
            result = analyze_one(url, reports_dir)
        except LLMBillingError as e:
            print(f"\nLLM billing / quota: {e}")
            print("   Stopping batch. Remove keys or set VEIL_LLM_PROVIDER=offline.\n")
            sys.exit(1)
        elapsed = time.time() - start

        if result["status"] == "done":
            dashboard_data["done"] += 1
            print(f"  OK {result['summary']}")
            print(f"  {elapsed:.1f}s | files {result['file_count']} | commits {result['commit_count']}")
        else:
            dashboard_data["errors"] += 1
            print(f"  Error: {result['error']}")

        dashboard_data["repos"].append(result)

        with open("dashboard_data.json", "w", encoding="utf-8") as f:
            json.dump(dashboard_data, f, ensure_ascii=False, indent=2)

        if i < len(REPOS):
            time.sleep(2)

    print("\n" + "=" * 60)
    print(f"\nDone: {dashboard_data['done']}/{len(REPOS)}")
    print(f"Errors: {dashboard_data['errors']}/{len(REPOS)}")
    print(f"\nReports: reports/")
    print(f"Dashboard data: dashboard_data.json")
    print(f"\nNext: python veil_dashboard.py")


if __name__ == "__main__":
    main()
