"""
analyzer/repo_analyzer.py
Analyze ingested repo data with an LLM or offline heuristics.

VEIL_LLM_PROVIDER:
  - openai | anthropic — cloud APIs (keys required)
  - offline | none — no API; heuristic summary from README, files, commits
If no keys are set, defaults to offline.
"""

import json
import os
import re
import urllib.error
import urllib.request


ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"

DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-4-6"
DEFAULT_OPENAI_MODEL = "gpt-4o"


def current_provider() -> str:
    """Which backend will run (for CLI messages)."""
    return _provider()


def _provider() -> str:
    explicit = os.environ.get("VEIL_LLM_PROVIDER", "").strip().lower()
    if explicit in ("offline", "none"):
        return "offline"
    if explicit in ("openai", "anthropic"):
        return explicit
    has_oai = bool(os.environ.get("OPENAI_API_KEY", "").strip())
    has_ant = bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())
    if has_oai and not has_ant:
        return "openai"
    if has_ant and not has_oai:
        return "anthropic"
    if has_oai and has_ant:
        return "openai"
    return "offline"


def _anthropic_model() -> str:
    return os.environ.get("ANTHROPIC_MODEL", DEFAULT_ANTHROPIC_MODEL).strip()


def _openai_model() -> str:
    return os.environ.get("OPENAI_MODEL", DEFAULT_OPENAI_MODEL).strip()


def _is_anthropic_billing_message(msg: str) -> bool:
    m = (msg or "").lower()
    return (
        "credit balance" in m
        or "purchase credits" in m
        or "plans & billing" in m
        or ("insufficient" in m and "credit" in m)
    )


def _is_openai_billing_payload(err_json: dict, raw: str) -> bool:
    err = err_json.get("error") or {}
    code = (err.get("code") or "").lower()
    msg = (err.get("message") or raw or "").lower()
    if code == "insufficient_quota":
        return True
    return "quota" in msg or "billing" in msg or "insufficient" in msg and "fund" in msg


class LLMBillingError(RuntimeError):
    """Configured LLM provider returned insufficient credits / quota."""


class RepoAnalyzer:
    def __init__(self, repo_data: dict):
        self.repo_data = repo_data

    def analyze(self) -> dict:
        p = _provider()
        if p == "offline":
            return self._analyze_offline()
        if p == "openai" and not os.environ.get("OPENAI_API_KEY", "").strip():
            raise RuntimeError("VEIL_LLM_PROVIDER=openai but OPENAI_API_KEY is not set.")
        if p == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY", "").strip():
            raise RuntimeError("VEIL_LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set.")

        prompt = self._build_prompt().replace("\x00", "").strip()
        if not prompt:
            raise RuntimeError("Prompt is empty; nothing to send to the API.")

        if p == "openai":
            raw = self._call_openai(prompt)
        else:
            raw = self._call_anthropic(prompt)
        return self._parse_response(raw)

    def _analyze_offline(self) -> dict:
        """No LLM: README, file list, commits, languages only."""
        rd = self.repo_data
        name = rd.get("name") or "repository"
        readme = (rd.get("readme") or "").strip()
        files = rd.get("files") or []
        commits = rd.get("git_log") or []
        langs = rd.get("languages") or []
        n_files = rd.get("file_count", len(files))
        n_commits = rd.get("commit_count", len(commits))

        one = self._offline_readme_title(readme) or f"Repo `{name}` ({n_files} sampled source/doc files)"
        purpose_intro = (
            "[Offline mode] Summary from README, file list, and commits only—no OpenAI/Anthropic API. "
            "Set API keys and rerun for full LLM analysis.\n\n"
        )
        purpose_body = self._offline_readme_blurb(readme)
        purpose = purpose_intro + (
            purpose_body or "README is empty or short. Open the repo locally to inspect structure."
        )

        top_paths = sorted({f.get("path", "").split("/")[0] for f in files if f.get("path")})[:12]
        arch = (
            f"Top-level paths from sampled files: {', '.join(top_paths) if top_paths else '(single dir or few files)'}.\n"
            f"Languages (from extensions): {', '.join(langs) if langs else 'none detected'}."
        )

        key_files = []
        for f in files[:12]:
            pth = f.get("path", "")
            if pth:
                key_files.append({"path": pth, "role": "File read by ingester (sample)"})

        tech_stack = [{"name": lang, "reason": "Inferred from file extensions in sample"} for lang in langs[:8]]

        if commits:
            recent = [f"[{c.get('date', '')}] {c.get('message', '')}" for c in commits[:5]]
            commit_story = "Recent commits:\n" + "\n".join(recent)
        else:
            commit_story = "No commit history or could not read git log."

        return {
            "one_line_summary": one[:500],
            "purpose": purpose[:4000],
            "architecture": arch[:4000],
            "key_files": key_files,
            "tech_stack": tech_stack,
            "commit_story": commit_story[:2000],
            "what_i_didnt_know": [
                "Offline mode does not deeply infer semantics, dependencies, or how to run the code.",
                "Use a local model (e.g. Ollama) or cloud API keys to improve the same pipeline.",
            ],
            "next_steps": [
                "Set OPENAI_API_KEY or ANTHROPIC_API_KEY and VEIL_LLM_PROVIDER, then rerun",
                "Or keep using offline reports from files and commits only",
            ],
        }

    @staticmethod
    def _offline_readme_title(readme: str) -> str:
        for line in readme.splitlines():
            s = line.strip()
            if not s:
                continue
            s = re.sub(r"^#+\s*", "", s).strip()
            return s[:300]
        return ""

    @staticmethod
    def _offline_readme_blurb(readme: str) -> str:
        if not readme.strip():
            return ""
        # First non-empty paragraph
        paras = [p.strip() for p in re.split(r"\n\s*\n", readme) if p.strip()]
        if not paras:
            return readme[:1500].strip()
        return paras[0][:2000]

    def _build_prompt(self) -> str:
        rd = self.repo_data
        files_summary = self._summarize_files(rd["files"])
        commits_summary = self._summarize_commits(rd["git_log"])

        return f"""You are VEIL, a repo understanding engine.
A developer built this repo using AI coding tools (Cursor, Copilot, etc.) and now doesn't fully understand what they built.
Your job: analyze this repo and explain it clearly so the developer can reclaim ownership of their own code.

Respond ONLY in this exact JSON format, no markdown, no preamble (all string values in English):
{{
  "one_line_summary": "One sentence: what this repo is",
  "purpose": "Purpose and why it exists (2-3 sentences)",
  "architecture": "How it is structured and works (3-5 sentences)",
  "key_files": [
    {{"path": "path/to/file", "role": "what this file does"}}
  ],
  "tech_stack": [
    {{"name": "tech name", "reason": "why used (inference ok)"}}
  ],
  "commit_story": "Development flow from commit history (2-3 sentences)",
  "what_i_didnt_know": [
    "Important facts the author may have overlooked"
  ],
  "next_steps": [
    "Concrete next steps if continuing this repo"
  ]
}}

=== REPO: {rd['name']} ===

README:
{rd['readme'][:2000] if rd['readme'] else '(none)'}

FILE STRUCTURE:
{files_summary}

RECENT COMMITS:
{commits_summary}

KEY FILE CONTENTS:
{self._key_file_contents(rd['files'])}
"""

    def _summarize_files(self, files: list) -> str:
        lines = []
        for f in files:
            size_kb = f["size"] / 1024
            lines.append(f"  {f['path']} ({size_kb:.1f}kb)")
        return "\n".join(lines[:50])

    def _summarize_commits(self, commits: list) -> str:
        if not commits:
            return "(no commits)"
        lines = []
        for c in commits[:20]:
            lines.append(f"  [{c['date']}] {c['message']} ({c['hash']})")
        return "\n".join(lines)

    def _key_file_contents(self, files: list) -> str:
        """Preferentially include likely-important file contents."""
        priority_exts = {".py", ".ts", ".js", ".go", ".rs"}
        priority_names = {"main.py", "app.py", "index.ts", "index.js", "server.py",
                          "runner.py", "agent.py", "main.ts", "config.py"}

        selected = []
        total_chars = 0
        max_chars = 8000

        for f in files:
            name = f["path"].split("/")[-1]
            if name in priority_names or f["ext"] in priority_exts:
                if total_chars + len(f["content"]) < max_chars:
                    selected.append(f)
                    total_chars += len(f["content"])

        result = []
        for f in selected[:8]:
            result.append(f"--- {f['path']} ---")
            result.append(f["content"][:1500])
            result.append("")

        return "\n".join(result)

    def _call_anthropic(self, prompt: str) -> str:
        key = os.environ.get("ANTHROPIC_API_KEY", "")
        body = {
            "model": _anthropic_model(),
            "max_tokens": 4096,
            "messages": [
                {
                    "role": "user",
                    "content": [{"type": "text", "text": prompt}],
                }
            ],
        }
        payload = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            ANTHROPIC_API_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01",
                "x-api-key": key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_raw = e.read().decode("utf-8", errors="replace")
            try:
                err_json = json.loads(err_raw)
                msg = err_json.get("error", {}).get("message", err_raw)
                err_type = err_json.get("error", {}).get("type", "")
            except json.JSONDecodeError:
                msg, err_type = err_raw, ""
            detail = f"{e.code} {e.reason}"
            if err_type:
                detail += f" ({err_type})"
            if _is_anthropic_billing_message(msg):
                raise LLMBillingError(msg) from e
            raise RuntimeError(f"Anthropic API request failed: {detail}. {msg}") from e

        blocks = data.get("content") or []
        for block in blocks:
            if isinstance(block, dict) and block.get("type") == "text":
                return block.get("text") or ""
        raise RuntimeError(f"Unexpected Anthropic response shape: {data!r}")

    def _call_openai(self, prompt: str) -> str:
        key = os.environ.get("OPENAI_API_KEY", "")
        body = {
            "model": _openai_model(),
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt}],
        }
        if os.environ.get("OPENAI_DISABLE_JSON_FORMAT", "").strip().lower() not in (
            "1",
            "true",
            "yes",
        ):
            body["response_format"] = {"type": "json_object"}
        payload = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            OPENAI_API_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_raw = e.read().decode("utf-8", errors="replace")
            try:
                err_json = json.loads(err_raw)
                err_obj = err_json.get("error") or {}
                msg = err_obj.get("message", err_raw)
            except json.JSONDecodeError:
                err_json, msg = {}, err_raw
            detail = f"{e.code} {e.reason}"
            if _is_openai_billing_payload(err_json, err_raw):
                raise LLMBillingError(msg) from e
            raise RuntimeError(f"OpenAI API request failed: {detail}. {msg}") from e

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(f"Unexpected OpenAI response shape: {data!r}")
        content = choices[0].get("message", {}).get("content")
        if content is None:
            raise RuntimeError(f"Unexpected OpenAI message shape: {data!r}")
        return content

    def _parse_response(self, raw: str) -> dict:
        try:
            clean = raw.strip()
            if clean.startswith("```"):
                clean = clean.split("```")[1]
                if clean.startswith("json"):
                    clean = clean[4:]
            return json.loads(clean)
        except Exception:
            return {
                "one_line_summary": "Analysis complete (parse error)",
                "raw": raw,
                "purpose": raw,
                "architecture": "",
                "key_files": [],
                "tech_stack": [],
                "commit_story": "",
                "what_i_didnt_know": [],
                "next_steps": [],
            }
