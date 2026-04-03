# VEIL

> Understand what you built—even when AI helped you build it.

VEIL ingests a GitHub or local repo and produces a readable report: purpose, structure, key files, tech stack, and commit story—so you can **own your own code** again.

**by ODD PLAYGROUND**

---

## Quick start

```bash
# Analyze a GitHub repo
python veil.py https://github.com/higuseonhye/agent-accountability-eval

# Analyze a local repo
python veil.py ./my-repo

# Custom report path
python veil.py https://github.com/higuseonhye/agentos_mvp --output agentos_report.md
```

## Environment

Set one of:

- `OPENAI_API_KEY` and/or `ANTHROPIC_API_KEY` for LLM analysis  
- Or omit keys / set `VEIL_LLM_PROVIDER=offline` for heuristic-only (no API credits)

See `analyzer/repo_analyzer.py` for provider selection.

## Layout

```
veil/
├── veil.py
├── ingester/repo_ingester.py   # Clone/read files, git log, README
├── analyzer/repo_analyzer.py   # LLM or offline analysis
└── reporter/report_generator.py
```

## Generated files (gitignored)

Running `veil.py` writes `report.md` (or `--output`). Running `veil_batch.py` writes `reports/*.md` and `dashboard_data.json` for `veil_dashboard.html`. Delete them anytime; they are reproducible. All new reports use English.

## Report contents

- One-line summary  
- Purpose  
- Architecture  
- Key files & roles  
- Tech stack & rationale  
- Commit story  
- Things you might have missed  
- Suggested next steps  

---

*VEIL — lift the veil on your repo.*
