"""
Executes validated Action objects. Every filesystem action is resolved against
SANDBOX_ROOT and checked to make sure it can't escape (no `..` traversal, no
absolute paths, no symlink tricks). This is what makes it safe to let an LLM
drive this at all in v0.
"""

import os
import shlex
import shutil
import subprocess
from pathlib import Path
from dataclasses import dataclass

from core.actions import Action, ActionType
from core.memory import Memory

SANDBOX_ROOT = Path(os.environ.get("AI_OS_SANDBOX", str(Path.home() / "ai-os-sandbox"))).resolve()
SANDBOX_ROOT.mkdir(parents=True, exist_ok=True)


@dataclass
class ExecutionResult:
    success: bool
    message: str
    output: str = ""


class SandboxViolation(Exception):
    pass


def _resolve_safe(relative_path: str) -> Path:
    """Resolve a path against the sandbox root and refuse to leave it."""
    if relative_path is None:
        raise SandboxViolation("No path provided")
    candidate = (SANDBOX_ROOT / relative_path).resolve()
    if SANDBOX_ROOT not in candidate.parents and candidate != SANDBOX_ROOT:
        raise SandboxViolation(
            f"Path '{relative_path}' resolves outside sandbox root ({SANDBOX_ROOT}). Refused."
        )
    return candidate


class Executor:
    def __init__(self, memory: Memory):
        self.memory = memory

    def run(self, action: Action) -> ExecutionResult:
        try:
            handler = getattr(self, f"_handle_{action.type.value}", None)
            if handler is None:
                return ExecutionResult(False, f"No handler for action type {action.type}")
            return handler(action)
        except SandboxViolation as e:
            return ExecutionResult(False, f"BLOCKED (sandbox violation): {e}")
        except Exception as e:
            return ExecutionResult(False, f"Error: {e}")

    def _handle_create_folder(self, action: Action) -> ExecutionResult:
        p = _resolve_safe(action.path)
        p.mkdir(parents=True, exist_ok=True)
        return ExecutionResult(True, f"Created folder {p.relative_to(SANDBOX_ROOT)}")

    def _handle_create_file(self, action: Action) -> ExecutionResult:
        p = _resolve_safe(action.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(action.content or "")
        return ExecutionResult(True, f"Created file {p.relative_to(SANDBOX_ROOT)}")

    def _handle_list_dir(self, action: Action) -> ExecutionResult:
        p = _resolve_safe(action.path or ".")
        if not p.exists():
            return ExecutionResult(False, f"{p} does not exist")
        entries = sorted(str(e.relative_to(SANDBOX_ROOT)) for e in p.iterdir())
        return ExecutionResult(True, f"Listed {p.relative_to(SANDBOX_ROOT)}", output="\n".join(entries) or "(empty)")

    def _handle_read_file(self, action: Action) -> ExecutionResult:
        p = _resolve_safe(action.path)
        if not p.is_file():
            return ExecutionResult(False, f"{p} is not a file")
        return ExecutionResult(True, f"Read {p.relative_to(SANDBOX_ROOT)}", output=p.read_text()[:4000])

    def _handle_move(self, action: Action) -> ExecutionResult:
        src = _resolve_safe(action.path)
        dst = _resolve_safe(action.destination)
        if not src.exists():
            return ExecutionResult(False, f"Source {src} does not exist")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return ExecutionResult(True, f"Moved {action.path} -> {action.destination}")

    def _handle_delete(self, action: Action) -> ExecutionResult:
        p = _resolve_safe(action.path)
        if not p.exists():
            return ExecutionResult(False, f"{p} does not exist")
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
        return ExecutionResult(True, f"Deleted {p.relative_to(SANDBOX_ROOT)}")

    def _handle_run_command(self, action: Action) -> ExecutionResult:
        # Action validation already enforced the command allowlist on the
        # tokenized argv[0] and rejected shell metacharacters (see
        # core/actions.py). We run with shell=False and the already-tokenized
        # argv list -- there is no shell here to interpret ';', '&', '&&',
        # '|', backticks, or '$()', so even if a malicious string slipped
        # past validation it can't chain into a second command.
        try:
            tokens = shlex.split(action.command)
        except ValueError as e:
            return ExecutionResult(False, f"Could not parse command: {e}")

        result = subprocess.run(
            tokens,
            shell=False,
            cwd=SANDBOX_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        ok = result.returncode == 0
        out = (result.stdout or "") + (result.stderr or "")
        return ExecutionResult(ok, f"Ran: {action.command}", output=out[:2000])

    def _handle_open_app(self, action: Action) -> ExecutionResult:
        # v0: just report what would happen. Real app-launching is OS-specific
        # and risky to wire up blind — deliberately stubbed for now.
        return ExecutionResult(True, f"[stub] Would open app: {action.app_name}")

    def _handle_remember(self, action: Action) -> ExecutionResult:
        self.memory.remember(action.key, action.value)
        return ExecutionResult(True, f"Remembered '{action.key}'")

    def _handle_recall(self, action: Action) -> ExecutionResult:
        val = self.memory.recall(action.key)
        if val is None:
            return ExecutionResult(False, f"No memory found for '{action.key}'")
        return ExecutionResult(True, f"Recalled '{action.key}'", output=val)

    def _handle_none(self, action: Action) -> ExecutionResult:
        return ExecutionResult(True, "No action taken")

    def _handle_clarify(self, action: Action) -> ExecutionResult:
        # Nothing to execute -- the "action" here is asking the user a
        # question instead of guessing at an ambiguous path/target/value.
        # success=True because asking is the correct behavior, not a failure.
        return ExecutionResult(True, f"Clarification needed: {action.question}")