"""
ingester/repo_ingester.py
Ingest a repo into the structure VEIL analyzes (files, git log, README).
"""

import os
import re
import subprocess
import tempfile
import shutil
from pathlib import Path
from typing import Optional


SKIP_DIRS = {".git", "node_modules", "__pycache__", "venv", ".venv", "dist", "build", ".next"}
SKIP_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".woff", ".ttf", ".eot", ".lock"}
MAX_FILE_SIZE = 50_000  # bytes
MAX_FILES = 80


class RepoIngester:
    def __init__(self, target: str):
        self.target = target
        self.is_github = target.startswith("https://github.com")
        self.local_path: Optional[Path] = None
        self._cloned = False

    def ingest(self) -> dict:
        if self.is_github:
            self.local_path = self._clone_repo()
        else:
            self.local_path = Path(self.target).resolve()

        repo_data = {
            "target": self.target,
            "local_path": str(self.local_path),
            "name": self.local_path.name,
            "files": self._read_files(),
            "git_log": self._read_git_log(),
            "readme": self._read_readme(),
            "file_count": 0,
            "commit_count": 0,
            "languages": [],
        }

        repo_data["file_count"] = len(repo_data["files"])
        repo_data["commit_count"] = len(repo_data["git_log"])
        repo_data["languages"] = self._detect_languages(repo_data["files"])

        if self._cloned:
            shutil.rmtree(self.local_path, ignore_errors=True)

        return repo_data

    def _clone_repo(self) -> Path:
        tmp = Path(tempfile.mkdtemp())
        print(f"   Cloning {self.target}...")
        result = subprocess.run(
            ["git", "clone", "--depth=50", self.target, str(tmp)],
            capture_output=True, text=True
        )
        if result.returncode != 0:
            raise RuntimeError(f"Git clone failed: {result.stderr}")
        self._cloned = True
        return tmp

    def _read_files(self) -> list[dict]:
        files = []
        count = 0

        for path in sorted(self.local_path.rglob("*")):
            if count >= MAX_FILES:
                break
            if not path.is_file():
                continue
            if any(skip in path.parts for skip in SKIP_DIRS):
                continue
            if path.suffix.lower() in SKIP_EXTS:
                continue
            if path.stat().st_size > MAX_FILE_SIZE:
                continue

            rel_path = str(path.relative_to(self.local_path))

            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue

            files.append({
                "path": rel_path,
                "ext": path.suffix,
                "size": path.stat().st_size,
                "content": content,
            })
            count += 1

        return files

    def _read_git_log(self) -> list[dict]:
        try:
            result = subprocess.run(
                ["git", "log", "--oneline", "--format=%H|%an|%ad|%s", "--date=short", "-n", "50"],
                capture_output=True, text=True, cwd=self.local_path
            )
            commits = []
            for line in result.stdout.strip().split("\n"):
                if not line:
                    continue
                parts = line.split("|", 3)
                if len(parts) == 4:
                    commits.append({
                        "hash": parts[0][:8],
                        "author": parts[1],
                        "date": parts[2],
                        "message": parts[3],
                    })
            return commits
        except Exception:
            return []

    def _read_readme(self) -> str:
        for name in ["README.md", "README.txt", "README", "readme.md"]:
            p = self.local_path / name
            if p.exists():
                return p.read_text(encoding="utf-8", errors="ignore")
        return ""

    def _detect_languages(self, files: list[dict]) -> list[str]:
        ext_map = {
            ".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript",
            ".js": "JavaScript", ".jsx": "JavaScript", ".go": "Go",
            ".rs": "Rust", ".java": "Java", ".rb": "Ruby",
            ".md": "Markdown", ".json": "JSON", ".yaml": "YAML", ".yml": "YAML",
            ".sh": "Shell", ".ps1": "PowerShell", ".html": "HTML", ".css": "CSS",
        }
        found = {}
        for f in files:
            lang = ext_map.get(f["ext"].lower())
            if lang:
                found[lang] = found.get(lang, 0) + 1

        return [lang for lang, _ in sorted(found.items(), key=lambda x: -x[1])]
