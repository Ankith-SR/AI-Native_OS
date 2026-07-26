"""
AI-native OS shell — v0

    python3 main.py

Type plain-language intent. It gets turned into a structured plan by a local
LLM (via Ollama), shown to you for confirmation, then executed inside a
sandboxed directory. Everything is logged to data/memory.db.
"""

import sys
import json

from core.llm import get_plan, LLMError
from core.executor import Executor, SANDBOX_ROOT
from core.memory import Memory


BANNER = f"""
╔══════════════════════════════════════════════╗
║   AI-NATIVE OS SHELL — v0                     ║
║   Sandbox: {str(SANDBOX_ROOT):<33}║
╚══════════════════════════════════════════════╝
Type your intent in plain English. 'history' to see recent actions. 'exit' to quit.
"""


def format_plan(plan) -> str:
    lines = [f"Plan: {plan.summary}", ""]
    for i, step in enumerate(plan.steps, 1):
        lines.append(f"  {i}. [{step.type.value}] {step.reasoning}")
        for field in ("path", "destination", "command", "app_name", "key", "question"):
            val = getattr(step, field, None)
            if val:
                lines.append(f"     {field}: {val}")
    return "\n".join(lines)


def main():
    memory = Memory()
    executor = Executor(memory)

    print(BANNER)

    while True:
        try:
            user_intent = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        if not user_intent:
            continue
        if user_intent.lower() in ("exit", "quit"):
            break
        if user_intent.lower() == "history":
            for ts, intent, atype, success, msg in memory.recent_history():
                status = "OK" if success else "FAIL"
                print(f"  [{status}] {intent!r} -> {atype}: {msg}")
            continue

        try:
            plan = get_plan(user_intent)
        except LLMError as e:
            print(f"⚠️  {e}")
            continue

        print("\n" + format_plan(plan))

        if all(s.type.value == "none" for s in plan.steps):
            continue

        if any(s.type.value == "clarify" for s in plan.steps):
            # Schema guarantees a clarify step is always alone in the plan
            # (see Plan.clarify_must_be_alone), so nothing else is queued up
            # behind it. Just surface the question and wait for the user's
            # next message -- don't show a confirm prompt for a non-action.
            continue

        confirm = input("\nExecute this plan? [y/N] ").strip().lower()
        if confirm != "y":
            print("Skipped.")
            continue

        for step in plan.steps:
            result = executor.run(step)
            status = "✓" if result.success else "✗"
            print(f"  {status} {result.message}")
            if result.output:
                print(f"    {result.output}")
            memory.log_action(
                user_intent=user_intent,
                action_type=step.type.value,
                action_json=json.dumps(step.model_dump()),
                success=result.success,
                message=result.message,
            )


if __name__ == "__main__":
    main()