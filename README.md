# AI-Native OS Shell — v0

A local, intent-driven execution layer. You type plain-language intent,
a local LLM (via Ollama) turns it into a small structured plan, you confirm,
it executes - sandboxed, logged, remembered.

## Setup (on your actual machine)

1. Install Ollama: https://ollama.com/download
2. Pull a model good at structured JSON output: ollama pull qwen2.5:7b
3. Install Python deps: pip install -r requirements.txt
4. Run: python main.py

All file/command actions are confined to ~/ai-os-sandbox (override with the
AI_OS_SANDBOX env var). Nothing outside that directory can be touched -
sandbox escape attempts (../, absolute paths, symlink tricks) are rejected
by core/executor.py before execution.

## What v0 actually does

- Plain language -> structured JSON plan (max 5 steps) -> your confirmation -> execution
- Actions: create/list/move/delete files & folders, read files, run a whitelisted
  set of shell commands (git, python, pip, node, npm, mkdir, ls, cat, pwd),
  remember/recall simple facts
- Every action is logged to data/memory.db (SQLite)
- open_app is currently a stub - deliberately not wired to real app-launching yet

## What v0 deliberately does NOT do yet

- No vector DB / semantic memory (add only if keyword recall proves insufficient)
- No multi-agent planning/execution/validation split (premature at this scale)
- No real desktop/window automation
- No unconfirmed autonomous execution - every plan is shown and confirmed first

## Architecture

main.py          - CLI loop: intent -> plan -> confirm -> execute -> log
core/llm.py      - Talks to local Ollama, validates JSON against the Plan schema
core/actions.py  - The actual safety boundary: fixed action types + command allowlist
core/executor.py - Runs validated actions, sandboxed to AI_OS_SANDBOX
core/memory.py   - SQLite key-value facts + full action history log

## Contributing

See CONTRIBUTING.md. Short version: the safety boundary in core/actions.py
and core/executor.py is the part to be most careful with - any change that
widens what the LLM can do needs a clear reason.

## License

MIT - see LICENSE.
