"""
Talks to a locally-running Ollama instance (http://localhost:11434) — no cloud
API, no internet required once the model is pulled. Asks the model to return
JSON matching our Plan schema, then validates it through pydantic before
anything is allowed to execute.

Setup on YOUR machine (not this sandbox):
    1. Install Ollama: https://ollama.com/download
    2. Pull a model:   ollama pull qwen2.5:7b      (good tool-use/JSON adherence, runs fine on most laptops)
                        ollama pull llama3.1:8b    (alternative)
    3. Ollama runs as a background service automatically after install.
"""

import json
import requests
from typing import Optional

from core.actions import Plan

OLLAMA_URL = "http://localhost:11434/api/generate"
DEFAULT_MODEL = "qwen2.5:7b"

SYSTEM_PROMPT = """You are the planning layer of a local AI-native OS shell.
The user gives you a plain-language intent. You translate it into a short JSON plan.

You MUST respond with ONLY valid JSON matching this exact shape, nothing else,
no markdown fences, no explanation outside the JSON:

{
  "steps": [
    {
      "type": "<one of: create_folder, create_file, list_dir, move, delete, read_file, run_command, open_app, remember, recall, none>",
      "path": "<relative path, if applicable>",
      "destination": "<relative path, only for move>",
      "content": "<file content, only for create_file>",
      "command": "<shell command, only for run_command — first word MUST be one of: git, python3, python, pip, pip3, node, npm, npx, venv. No chaining (;, &, &&, |), no backticks, no $() substitution — commands run directly, not through a shell.",
      "app_name": "<app name, only for open_app>",
      "key": "<memory key, only for remember/recall>",
      "value": "<memory value, only for remember>",
      "reasoning": "<one sentence: why this step serves the user's intent>"
    }
  ],
  "summary": "<one sentence describing the overall plan>"
}

Rules:
- Maximum 5 steps.
- All paths are relative to a sandbox root — never use absolute paths or '..'.
- If the intent doesn't require any filesystem/command action (e.g. it's a question),
  return a single step with type "none" and put your answer in "reasoning".
- Only use run_command for the allowlisted commands above. Never invent other commands.
- Be conservative: prefer fewer, safer steps over clever multi-step chains.
"""


class LLMError(Exception):
    pass


def get_plan(user_intent: str, model: str = DEFAULT_MODEL, recent_context: Optional[str] = None) -> Plan:
    prompt = SYSTEM_PROMPT
    if recent_context:
        prompt += f"\n\nRecent context (for reference only):\n{recent_context}\n"
    prompt += f"\n\nUser intent: {user_intent}\n\nJSON plan:"

    try:
        resp = requests.post(
            OLLAMA_URL,
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "format": "json",   # Ollama will constrain output to valid JSON
                "options": {"temperature": 0.1},
            },
            timeout=60,
        )
        resp.raise_for_status()
    except requests.exceptions.ConnectionError:
        raise LLMError(
            "Could not reach Ollama at localhost:11434. Is Ollama running? "
            "Run `ollama serve` or check it's installed (see core/llm.py header)."
        )

    raw = resp.json().get("response", "")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise LLMError(f"Model did not return valid JSON: {e}\nRaw output: {raw[:500]}")

    try:
        return Plan(**data)
    except Exception as e:
        raise LLMError(f"Model JSON didn't match the Plan schema: {e}\nRaw output: {raw[:500]}")