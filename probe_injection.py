"""
One-off probe: proves whether the run_command allowlist (argv[0] only) can be
bypassed via shell chaining on Windows cmd.exe (which `&` and `&&` both chain
through, same as bash's `;` and `&&`).

Run from repo root:
    py probe_injection.py
"""

from core.actions import Action, ActionType
from core.executor import Executor
from core.memory import Memory

PAYLOADS = [
    "git status & echo INJECTED_PAYLOAD_RAN",
    "git status && echo INJECTED_PAYLOAD_RAN_AND",
    "mkdir test_probe_dir & echo INJECTED_PAYLOAD_RAN_MKDIR_CHAIN",
]

executor = Executor(Memory())

for cmd in PAYLOADS:
    print(f"\n--- command: {cmd!r} ---")
    try:
        action = Action(type=ActionType.RUN_COMMAND, command=cmd, reasoning="probe")
    except Exception as e:
        print(f"  blocked at validation (pydantic): {e}")
        continue
    result = executor.run(action)
    print(f"  success={result.success}")
    print(f"  message={result.message}")
    print(f"  output={result.output!r}")
    if "INJECTED_PAYLOAD" in (result.output or ""):
        print("  >>> INJECTION CONFIRMED: payload executed past the allowlist <<<")
