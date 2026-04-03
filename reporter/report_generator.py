"""
reporter/report_generator.py
Turn analysis output into a Markdown report.
"""

from datetime import datetime
from pathlib import Path


class ReportGenerator:
    def __init__(self, repo_data: dict, analysis: dict):
        self.repo_data = repo_data
        self.analysis = analysis

    def generate(self, output_path: str = "report.md") -> str:
        report = self._build_report()
        Path(output_path).write_text(report, encoding="utf-8")
        return report

    def _build_report(self) -> str:
        rd = self.repo_data
        an = self.analysis
        now = datetime.now().strftime("%Y-%m-%d %H:%M")

        sections = []

        sections.append(f"# VEIL Report: `{rd['name']}`")
        sections.append(f"*Generated: {now}*")
        sections.append(f"*Source: {rd['target']}*")
        sections.append("")

        sections.append("## One-line summary")
        sections.append(f"> {an.get('one_line_summary', '')}")
        sections.append("")

        sections.append("## At a glance")
        sections.append(f"- Files (sampled): {rd['file_count']}")
        sections.append(f"- Commits (sampled): {rd['commit_count']}")
        sections.append(f"- Languages: {', '.join(rd['languages'])}")
        sections.append("")

        sections.append("## Purpose")
        sections.append(an.get("purpose", ""))
        sections.append("")

        sections.append("## Architecture")
        sections.append(an.get("architecture", ""))
        sections.append("")

        key_files = an.get("key_files", [])
        if key_files:
            sections.append("## Key files")
            for kf in key_files:
                sections.append(f"- **`{kf.get('path', '')}`** — {kf.get('role', '')}")
            sections.append("")

        tech = an.get("tech_stack", [])
        if tech:
            sections.append("## Tech stack")
            for t in tech:
                sections.append(f"- **{t.get('name', '')}**: {t.get('reason', '')}")
            sections.append("")

        sections.append("## Commit story")
        sections.append(an.get("commit_story", ""))
        sections.append("")

        unknown = an.get("what_i_didnt_know", [])
        if unknown:
            sections.append("## What you might have missed")
            for item in unknown:
                sections.append(f"- {item}")
            sections.append("")

        next_steps = an.get("next_steps", [])
        if next_steps:
            sections.append("## Next steps")
            for i, step in enumerate(next_steps, 1):
                sections.append(f"{i}. {step}")
            sections.append("")

        commits = rd.get("git_log", [])
        if commits:
            sections.append(f"## Recent commits (up to {min(len(commits), 20)})")
            sections.append("```")
            for c in commits[:20]:
                sections.append(f"[{c['date']}] {c['message']} ({c['hash']})")
            sections.append("```")
            sections.append("")

        sections.append("---")
        sections.append("*VEIL by ODD PLAYGROUND — own what you built*")

        return "\n".join(sections)
